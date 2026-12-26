#!/usr/bin/env bash
# Render deploy/.env for the deployment stack (deploy/docker-compose.deploy.yml).
#
# This is the single source of truth for deploy-time configuration. Both the
# deploy job and the rollback job in .github/workflows/deploy.yml call it, so
# a rollback can never restore the service with a different environment than
# the deploy that preceded it.
#
# Local development does NOT use this file. Bare-metal dev is configured by
# backend/.env and frontend/.env (templates: backend/.env.example,
# frontend/.env.example) and never reads deploy/.env. Keeping the two apart is
# checked by scripts/validate_env_contract.py.
#
# Secret values arrive through the environment, never as arguments -- arguments
# are visible in the process list to every user on the host.
#
#   POSTGRES_PASSWORD  required   database superuser password
#   JWT_SECRET         required   signs every login token
#   REDIS_PASSWORD     required   Redis ACL password for the REDIS_USER below
#   MEMORY_DB_PASSWORD required   password of the memory-only DB role cloud360_memory
#   SUPABASE_URL       required   hosted identity project URL
#   SUPABASE_SERVICE_ROLE_KEY required   backend-only identity admin key
#   SUPABASE_ANON_KEY  optional    public anon key if the adapter needs it
#   CLOUD360_BOOTSTRAP_ADMIN_PASSWORD optional one-time admin bootstrap password
#   OPENROUTER_API_KEY required for a staging deploy -- enforced by the deploy job
#                      in .github/workflows/deploy.yml, NOT here: this script
#                      accepts it empty so the rollback job can always render.
#                      Empty = A1 generation disabled and the brain entry page
#                      (U13) fails every turn.
#   N8N_WEBHOOK_URL    optional   dynamic architecture icons
#   N8N_USER           optional   basic auth for the n8n webhook
#   N8N_PASSWORD       optional   basic auth for the n8n webhook
#   APP_ENV            optional   defaults to staging
#   COST_PRICING_USE_SDK optional   auto|1|0 for C1 pricing client
#
# Catalog-price credentials (ADR-0018 §1 / §5) — optional; empty is fine:
#   AWS_ACCESS_KEY_ID       optional   IAM user limited to pricing:GetProducts etc.
#   AWS_SECRET_ACCESS_KEY   optional   pair for the key above (never commit a real value)
#   AWS_DEFAULT_REGION      optional   defaults to us-east-1
#   GCP_BILLING_API_KEY     optional   C1 GCP Cloud Billing Catalog (needed for GCP diagrams)
# Billing / usage APIs (Cost Explorer, CUR, …) stay forbidden — do not add those keys.
#
# LLM_PROVIDER is pinned to openrouter here and is not overridable: the other
# mode (cli) needs an interactively logged-in claude CLI, which a container
# does not have.
#
# The brain-infra (U1) variables below are LITERALS, not secrets, and therefore
# deliberately do NOT arrive through the environment: REDIS_USER,
# EMBEDDING_PROVIDER, REDIS_URL, OLLAMA_BASE_URL, OLLAMA_EMBED_MODEL,
# FASTEMBED_MODEL and BRAIN_SESSION_HISTORY_MAX (U10; a literal 200, not a
# credential -- see deploy/.env.example for why it has no default in code), plus
# the five BRAIN_ROUTER_* variables (U11 intent-router; model name, timeout,
# per-turn call cap, retry count and the confidence threshold; the model must be
# an OpenRouter DECISIONS model such as typesafe/jev-1.14 -- routing calls the
# Decisions API, ADR-0024 -- or every turn fails). The threshold is
# the only one of the five the backend refuses to start without (BR3.4), and it
# is still a literal, not a credential -- routing it through a repository secret
# that does not exist would write an EMPTY string and turn a good merge red. Routing them through deploy.yml's `env:` map would need six
# repository secrets that do not exist, so each would resolve to the EMPTY
# STRING and be written as such -- and EMBEDDING_PROVIDER is required with no
# default (contract K-01: "偵測不到選定提供者時須大聲失敗"), so the backend
# would refuse to start, the deploy would go red, and the automatic rollback
# plus revert PR would fire on a perfectly good merge. Only REDIS_PASSWORD is a
# credential and only it comes from the environment.
#
# Usage: deploy/render-env.sh [output-path]   (default: deploy/.env)

set -euo pipefail

OUT="${1:-deploy/.env}"

missing=""
[ -n "${POSTGRES_PASSWORD:-}" ] || missing="${missing} POSTGRES_PASSWORD"
[ -n "${JWT_SECRET:-}" ] || missing="${missing} JWT_SECRET"
# REDIS_PASSWORD has no fallback anywhere: the deploy compose reads it without
# `:-`, and the ACL user it belongs to is the only identity the app may connect
# as. An empty value does not fail loudly on its own -- it would render an ACL
# user with an empty password -- so it must be refused here. This is also the
# ONLY missing-value guard on the rollback path: that job has no equivalent of
# the deploy job's "Require the secrets that must not default" step.
[ -n "${REDIS_PASSWORD:-}" ] || missing="${missing} REDIS_PASSWORD"
# MEMORY_DB_PASSWORD (merge-blockers row 20/29): the password of the memory-only
# database role cloud360_memory. schema_rbac.sql creates that role WITHOUT a
# password; deploy.yml sets it from this value after the stack is up. The
# backend builds its memory-only connection from it. Empty must be refused for
# the same reason as REDIS_PASSWORD -- and the rollback path has no other guard.
[ -n "${MEMORY_DB_PASSWORD:-}" ] || missing="${missing} MEMORY_DB_PASSWORD"
[ -n "${SUPABASE_URL:-}" ] || missing="${missing} SUPABASE_URL"
[ -n "${SUPABASE_SERVICE_ROLE_KEY:-}" ] || missing="${missing} SUPABASE_SERVICE_ROLE_KEY"
if [ -n "${missing}" ]; then
  echo "render-env.sh: missing required value(s):${missing}" >&2
  exit 1
fi

# docker compose interpolates ${...} and $NAME inside --env-file values, so a
# credential containing '$' is silently TRUNCATED rather than rejected:
# POSTGRES_PASSWORD=ab$cd reaches postgres as "ab", the stack starts, and
# nothing anywhere reports that the database is running on a two-character
# password. Refuse the value instead of shipping a weakened one.
# Access Key IDs are normally AKIA… alphanumerics (no '$'), but include them
# in the same guard as secrets so a malformed secret paste cannot truncate.
# REDIS_PASSWORD belongs here for exactly the reason in the paragraph above, and
# its failure is even quieter than the database one: Redis accepts the truncated
# password as the ACL user's password, `redis-cli ping` still answers PONG, the
# healthcheck still passes, and the session store runs on "ab".
for name in POSTGRES_PASSWORD JWT_SECRET REDIS_PASSWORD MEMORY_DB_PASSWORD SUPABASE_SERVICE_ROLE_KEY SUPABASE_ANON_KEY N8N_PASSWORD GCP_BILLING_API_KEY AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY; do
  eval "value=\${${name}:-}"
  case "${value}" in
    *'$'*)
      echo "render-env.sh: ${name} contains '\$', which docker compose would" >&2
      echo "silently truncate when reading deploy/.env. Use a value without it" >&2
      echo "-- e.g. openssl rand -hex 32." >&2
      exit 1
      ;;
  esac
done

# 077 so the rendered file is not world-readable even for the instant it exists.
umask 077
cat > "${OUT}" <<EOF
POSTGRES_USER=postgres
POSTGRES_PASSWORD=${POSTGRES_PASSWORD}
POSTGRES_DB=cloud360
JWT_SECRET=${JWT_SECRET}
CLOUD360_BOOTSTRAP_ADMIN_PASSWORD=${CLOUD360_BOOTSTRAP_ADMIN_PASSWORD:-}
LLM_PROVIDER=openrouter
OPENROUTER_API_KEY=${OPENROUTER_API_KEY:-}
ANTHROPIC_BASE_URL=https://openrouter.ai/api
ANTHROPIC_DEFAULT_SONNET_MODEL=google/gemini-3.8-flash
LLM_MODEL=google/gemini-3.8-flash
LLM_MAX_OUTPUT_TOKENS=12000
LLM_XML_CONTEXT_MAX_CHARS=32000
N8N_WEBHOOK_URL=${N8N_WEBHOOK_URL:-}
N8N_USER=${N8N_USER:-}
N8N_PASSWORD=${N8N_PASSWORD:-}
APP_ENV=${APP_ENV:-staging}
PUBLIC_URL=https://cloud360.danniel.cc
FRONTEND_HOST_PORT=8090
CLOUDFLARED_CREDENTIALS_FILE=${HOME}/.cloudflared/b460a579-9e0d-42f1-a31d-c84d35bef065.json
COST_PRICING_USE_SDK=${COST_PRICING_USE_SDK:-0}
AWS_ACCESS_KEY_ID=${AWS_ACCESS_KEY_ID:-}
AWS_SECRET_ACCESS_KEY=${AWS_SECRET_ACCESS_KEY:-}
AWS_DEFAULT_REGION=${AWS_DEFAULT_REGION:-us-east-1}
GCP_BILLING_API_KEY=${GCP_BILLING_API_KEY:-}
REDIS_URL=redis://redis:6379/0
REDIS_USER=cloud360
REDIS_PASSWORD=${REDIS_PASSWORD}
MEMORY_DB_PASSWORD=${MEMORY_DB_PASSWORD}
EMBEDDING_PROVIDER=ollama
OLLAMA_BASE_URL=http://ollama:11434
OLLAMA_EMBED_MODEL=bge-m3
FASTEMBED_MODEL=multilingual-e5-large
EMBEDDING_TIMEOUT_SEC=10
BRAIN_SESSION_HISTORY_MAX=200
BRAIN_ROUTER_MODEL=typesafe/jev-1.14
BRAIN_ROUTER_TIMEOUT_SEC=5
BRAIN_ROUTER_MAX_CALLS_PER_TURN=1
BRAIN_ROUTER_MAX_RETRIES=0
BRAIN_ROUTER_CONFIDENCE_THRESHOLD=0.7
SUPABASE_URL=${SUPABASE_URL}
SUPABASE_SERVICE_ROLE_KEY=${SUPABASE_SERVICE_ROLE_KEY}
SUPABASE_ANON_KEY=${SUPABASE_ANON_KEY:-}
AUTH_CALLBACK_ORIGIN=https://cloud360.danniel.cc
EOF
