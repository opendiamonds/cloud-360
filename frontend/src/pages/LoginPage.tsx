import React, { useEffect, useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useAuth } from '../context/auth-context';
import { apiUrl } from '../config/api';

interface CatalogRole {
  role: string;
  display_name: string;
  features: string[];
}

type Step =
  | 'signin'
  | 'register'
  | 'verify_email'
  | 'challenge'
  | 'enroll'
  | 'recovery'
  | 'bind_legacy'
  | 'complete_username'
  | 'forgot'
  | 'reset';

const SHOW_DEMO_QUICK_USERS =
  import.meta.env.DEV || import.meta.env.VITE_ENABLE_DEMO_QUICK_USERS === 'true';

const inputClass =
  'w-full px-5 py-4 bg-slate-800/50 border border-slate-700 text-white rounded-2xl focus:outline-none focus:ring-2 focus:ring-blue-500/50 font-medium placeholder-slate-500';

function qrImageSrc(qrSvg: string): string {
  const raw = (qrSvg || '').trim();
  if (!raw) return '';
  if (raw.startsWith('data:image/')) return raw;
  if (raw.startsWith('<svg') || raw.startsWith('<?xml')) {
    return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(raw)}`;
  }
  return '';
}

async function copyText(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // 權限或焦點不足時改走選取複製。
  }
  const area = document.createElement('textarea');
  area.value = text;
  area.setAttribute('readonly', '');
  area.style.position = 'fixed';
  area.style.left = '-9999px';
  document.body.appendChild(area);
  area.select();
  try {
    return document.execCommand('copy');
  } finally {
    document.body.removeChild(area);
  }
}

export const LoginPage: React.FC = () => {
  const [step, setStep] = useState<Step>('signin');
  const [email, setEmail] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [requestedRole, setRequestedRole] = useState('');
  const [catalog, setCatalog] = useState<CatalogRole[]>([]);
  const [useLegacyUsername, setUseLegacyUsername] = useState(false);
  const [challengeId, setChallengeId] = useState('');
  const [totp, setTotp] = useState('');
  const [recoveryCode, setRecoveryCode] = useState('');
  const [useRecovery, setUseRecovery] = useState(false);
  const [enrollSecret, setEnrollSecret] = useState('');
  const [otpauthUrl, setOtpauthUrl] = useState('');
  const [qrSvg, setQrSvg] = useState('');
  const [generatedQrSrc, setGeneratedQrSrc] = useState('');
  const qrSrc = qrImageSrc(qrSvg) || generatedQrSrc;
  const [recoveryCodes, setRecoveryCodes] = useState<string[]>([]);
  const [savedCodes, setSavedCodes] = useState(false);
  const [copiedRecovery, setCopiedRecovery] = useState(false);
  const [legacyStep, setLegacyStep] = useState(1);
  const [resetToken, setResetToken] = useState('');
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [showHelper, setShowHelper] = useState(false);

  const { login } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const paramKey = params.toString();
  const [appliedParamKey, setAppliedParamKey] = useState<string | null>(null);

  // 網址參數在 render 期間對齊，避免 effect 內同步 setState（react-hooks/set-state-in-effect）。
  if (appliedParamKey !== paramKey) {
    setAppliedParamKey(paramKey);
    const reset = params.get('reset');
    const googleNext = params.get('google_next');
    const googleError = params.get('google_error');
    const cid = params.get('challenge_id') || '';
    if (googleError) {
      setError('未完成 Google 登入');
      setStep('signin');
    } else if (reset) {
      setResetToken(reset);
      setStep('reset');
    } else if (googleNext) {
      setChallengeId(cid);
      if (googleNext === 'complete_username') setStep('complete_username');
      else if (googleNext === 'enroll') setStep('enroll');
      else if (googleNext === 'challenge') setStep('challenge');
    }
  }

  useEffect(() => {
    if (step !== 'register') return;
    let cancelled = false;
    fetch(apiUrl('/api/auth/roles/catalog'))
      .then((r) => r.json())
      .then((d) => {
        if (cancelled) return;
        const roles: CatalogRole[] = d.roles || [];
        setCatalog(roles);
        if (roles.length && !requestedRole) setRequestedRole(roles[0].role);
      })
      .catch(() => {
        if (!cancelled) setCatalog([]);
      });
    return () => {
      cancelled = true;
    };
  }, [step, requestedRole]);

  const verifyToken = params.get('verify') || '';

  useEffect(() => {
    if (!verifyToken) return;
    let cancelled = false;
    fetch(apiUrl(`/api/auth/verify-email?token=${encodeURIComponent(verifyToken)}`))
      .then(async (res) => {
        const data = await res.json();
        if (cancelled) return;
        if (!res.ok) {
          setError(typeof data.detail === 'string' ? data.detail : '連結無效或過期');
          setStep('signin');
          return;
        }
        const next = data.next === 'challenge' ? 'challenge' : 'enroll';
        const cid = typeof data.challenge_id === 'string' ? data.challenge_id : '';
        setChallengeId(cid);
        setStep(next);
        if (cid) {
          navigate(`/login?google_next=${next}&challenge_id=${encodeURIComponent(cid)}`, {
            replace: true,
          });
        }
      })
      .catch(() => {
        if (!cancelled) setError('連線失敗，請檢查後端是否啟動');
      });
    return () => {
      cancelled = true;
    };
  }, [verifyToken, navigate]);

  const selectedCatalog = catalog.find((c) => c.role === requestedRole);

  const applyNext = async (data: Record<string, unknown>) => {
    const next = String(data.next || '');
    if (next === 'session') {
      const token = String(data.access_token || '');
      if (!token) {
        setError('登入失敗');
        return;
      }
      await login(String(data.username || ''), token, (data.role as string | null) ?? null);
      if (data.authorization_status === 'pending') navigate('/waiting-approval');
      else navigate('/');
      return;
    }
    if (typeof data.challenge_id === 'string') setChallengeId(data.challenge_id);
    if (next === 'verify_email') setStep('verify_email');
    else if (next === 'challenge') setStep('challenge');
    else if (next === 'enroll') {
      setStep('enroll');
      if (typeof data.challenge_id === 'string' && data.challenge_id) {
        navigate(`/login?google_next=enroll&challenge_id=${encodeURIComponent(data.challenge_id)}`, { replace: true });
      }
    }
    else if (next === 'bind_legacy') {
      setLegacyStep(1);
      setStep('bind_legacy');
    } else if (next === 'complete_username') setStep('complete_username');
    else setError('登入失敗');
  };

  const postJson = async (path: string, body: unknown) => {
    const response = await fetch(apiUrl(path), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    const data = await response.json().catch(() => ({}));
    return { response, data };
  };

  const handleSignIn = async (e: React.FormEvent) => {
    e.preventDefault();
    if (useLegacyUsername) {
      if (!username.trim() || !password.trim()) {
        setError('請輸入帳號與密碼');
        return;
      }
    } else if (!email.trim() || !password.trim()) {
      setError('請輸入信箱與密碼');
      return;
    }
    setError(null);
    setIsSubmitting(true);
    try {
      const body = useLegacyUsername
        ? { username, password }
        : { email, password };
      const { response, data } = await postJson('/api/auth/login', body);
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : '登入失敗');
      await applyNext(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : '連線失敗，請檢查後端是否啟動');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!username.trim() || !email.trim() || !password.trim()) {
      setError('請填寫帳號、信箱與密碼');
      return;
    }
    if (password !== confirmPassword) {
      setError('兩次輸入的密碼不一致');
      return;
    }
    if (password.length < 6) {
      setError('密碼長度至少需要 6 個字元');
      return;
    }
    if (!requestedRole) {
      setError('請選擇欲申請的角色');
      return;
    }
    setError(null);
    setIsSubmitting(true);
    try {
      const { response, data } = await postJson('/api/auth/register', {
        username,
        email,
        password,
        requested_role: requestedRole,
      });
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : '註冊失敗');
      await applyNext(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : '連線失敗，請檢查後端是否啟動');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleChallenge = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setIsSubmitting(true);
    try {
      const payload = useRecovery
        ? { challenge_id: challengeId, recovery_code: recoveryCode }
        : { challenge_id: challengeId, totp: totp.replace(/\D/g, '') };
      const { response, data } = await postJson('/api/auth/mfa/challenge', payload);
      if (response.status === 410) {
        setStep('signin');
        throw new Error(typeof data.detail === 'string' ? data.detail : '請重新登入');
      }
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : '驗證碼不正確或已過期');
      await applyNext(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : '連線失敗，請檢查後端是否啟動');
    } finally {
      setIsSubmitting(false);
    }
  };

  useEffect(() => {
    if (step !== 'enroll' || !challengeId || enrollSecret) return;
    let cancelled = false;
    postJson('/api/auth/mfa/enroll', { challenge_id: challengeId })
      .then(({ response, data }) => {
        if (cancelled) return;
        if (!response.ok) {
          setError(typeof data.detail === 'string' ? data.detail : '無法開始綁定');
          return;
        }
        if (data.next === 'challenge') {
          setStep('challenge');
          return;
        }
        setEnrollSecret(data.secret || '');
        setOtpauthUrl(data.otpauth_url || '');
        setQrSvg(typeof data.qr_svg === 'string' ? data.qr_svg : '');
      })
      .catch(() => {
        if (!cancelled) setError('連線失敗，請檢查後端是否啟動');
      });
    return () => {
      cancelled = true;
    };
  }, [step, challengeId, enrollSecret]);

  useEffect(() => {
    if (step !== 'enroll' || qrImageSrc(qrSvg) || !otpauthUrl) return;
    let cancelled = false;
    import('qrcode')
      .then((mod) => mod.toDataURL(otpauthUrl, { margin: 1, width: 192, errorCorrectionLevel: 'M' }))
      .then((url) => {
        if (!cancelled) setGeneratedQrSrc(url);
      })
      .catch(() => {
        if (!cancelled) setGeneratedQrSrc('');
      });
    return () => {
      cancelled = true;
    };
  }, [step, qrSvg, otpauthUrl]);

  const handleEnrollConfirm = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setIsSubmitting(true);
    try {
      const { response, data } = await postJson('/api/auth/mfa/enroll/confirm', {
        challenge_id: challengeId,
        totp: totp.replace(/\D/g, ''),
      });
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : '驗證碼不正確或已過期');
      setRecoveryCodes(Array.isArray(data.recovery_codes) ? data.recovery_codes : []);
      setSavedCodes(false);
      setCopiedRecovery(false);
      setStep('recovery');
    } catch (err) {
      setError(err instanceof Error ? err.message : '連線失敗，請檢查後端是否啟動');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleCopyRecoveryCodes = async () => {
    if (!recoveryCodes.length) return;
    const copied = await copyText(recoveryCodes.join('\n'));
    if (copied) {
      setCopiedRecovery(true);
      setError(null);
      return;
    }
    const list = document.querySelector('[data-testid="recovery-codes-list"]');
    if (list) {
      const range = document.createRange();
      range.selectNodeContents(list);
      const selection = window.getSelection();
      selection?.removeAllRanges();
      selection?.addRange(range);
    }
    setCopiedRecovery(false);
    setError('無法自動複製，已選取全部恢復碼，請按 Command+C 或 Ctrl+C');
  };

  const handleRecoveryAck = async () => {
    if (!savedCodes) return;
    setError(null);
    setIsSubmitting(true);
    try {
      const { response, data } = await postJson('/api/auth/mfa/recovery/ack', {
        challenge_id: challengeId,
      });
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : '請先保存恢復碼');
      await applyNext(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : '連線失敗，請檢查後端是否啟動');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleLegacyBind = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setIsSubmitting(true);
    try {
      const { response, data } = await postJson('/api/auth/legacy/bind', {
        challenge_id: challengeId,
        email,
      });
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : '綁定失敗');
      setLegacyStep(2);
      await applyNext(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : '連線失敗，請檢查後端是否啟動');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleCompleteUsername = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setIsSubmitting(true);
    try {
      const { response, data } = await postJson('/api/auth/google/complete-username', {
        challenge_id: challengeId,
        username,
      });
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : '帳號無法使用');
      await applyNext(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : '連線失敗，請檢查後端是否啟動');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleForgot = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setIsSubmitting(true);
    try {
      const { response, data } = await postJson('/api/auth/password/forgot', { email });
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : '請稍後再試');
      setNotice(typeof data.detail === 'string' ? data.detail : '若此信箱已註冊，你會收到重設說明');
    } catch (err) {
      setError(err instanceof Error ? err.message : '連線失敗，請檢查後端是否啟動');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleReset = async (e: React.FormEvent) => {
    e.preventDefault();
    if (password !== confirmPassword) {
      setError('兩次輸入的密碼不一致');
      return;
    }
    setError(null);
    setIsSubmitting(true);
    try {
      const { response, data } = await postJson('/api/auth/password/reset', {
        token: resetToken,
        password,
      });
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : '憑證無效或過期');
      setNotice(typeof data.detail === 'string' ? data.detail : '密碼已更新，下次登入仍須第二因子');
      setStep('signin');
      setPassword('');
      setConfirmPassword('');
    } catch (err) {
      setError(err instanceof Error ? err.message : '連線失敗，請檢查後端是否啟動');
    } finally {
      setIsSubmitting(false);
    }
  };

  const title = useMemo(() => {
    if (step === 'register') return '建立新帳號';
    if (step === 'forgot' || step === 'reset') return '重設密碼';
    return 'Cloud-360';
  }, [step]);

  return (
    <div className="relative min-h-screen w-screen flex items-center justify-center bg-slate-900 overflow-hidden font-sans">
      <div className="absolute top-[-20%] left-[-10%] w-[600px] h-[600px] bg-blue-600/30 rounded-full blur-[120px] animate-pulse duration-[8000ms]"></div>
      <div className="absolute bottom-[-20%] right-[-10%] w-[500px] h-[500px] bg-purple-600/20 rounded-full blur-[100px] animate-pulse duration-[6000ms]"></div>

      <div
        data-testid="login-card"
        className="relative w-full max-w-md mx-4 p-8 md:p-10 bg-white/5 backdrop-blur-2xl border border-white/10 rounded-[2.5rem] shadow-[0_30px_100px_rgba(0,0,0,0.5)] z-10 flex flex-col gap-6 transition-all duration-300 max-h-[95vh] overflow-y-auto"
      >
        <div className="text-center">
          <h2 className="text-3xl font-extrabold text-white tracking-tight">{title}</h2>
          <p className="text-sm text-slate-400 mt-2 font-medium">多雲架構設計與智慧維運平台</p>
        </div>

        {error && (
          <div data-testid="login-error" className="p-4 bg-red-500/10 border border-red-500/20 rounded-2xl text-red-300 text-sm">
            <span className="font-semibold">{error}</span>
          </div>
        )}
        {notice && (
          <div data-testid="login-notice" className="p-4 bg-blue-500/10 border border-blue-500/20 rounded-2xl text-blue-200 text-sm">
            {notice}
          </div>
        )}

        {step === 'signin' && (
          <form onSubmit={handleSignIn} className="flex flex-col gap-5">
            {!useLegacyUsername ? (
              <div className="flex flex-col gap-1.5">
                <label className="text-xs font-bold text-slate-300 tracking-wider uppercase ml-1">信箱</label>
                <input
                  data-testid="login-email-input"
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="請輸入您的信箱"
                  className={inputClass}
                />
              </div>
            ) : (
              <div className="flex flex-col gap-1.5">
                <label className="text-xs font-bold text-slate-300 tracking-wider uppercase ml-1">帳號</label>
                <input
                  data-testid="login-username-input"
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="請輸入您的帳號"
                  className={inputClass}
                />
              </div>
            )}
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-bold text-slate-300 tracking-wider uppercase ml-1">密碼</label>
              <input
                data-testid="login-password-input"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="請輸入密碼"
                className={inputClass}
              />
            </div>
            <button
              data-testid="login-submit-button"
              type="submit"
              disabled={isSubmitting}
              className="w-full py-4 bg-gradient-to-r from-blue-600 to-indigo-600 text-white font-bold rounded-2xl disabled:opacity-50"
            >
              {isSubmitting ? '登入中…' : '登入系統'}
            </button>
            <button
              data-testid="login-google-button"
              type="button"
              onClick={() => {
                window.location.href = apiUrl('/api/auth/google/start');
              }}
              className="w-full py-3 border border-slate-600 text-slate-200 rounded-2xl"
            >
              使用 Google 登入
            </button>
          </form>
        )}

        {step === 'register' && (
          <form onSubmit={handleRegister} className="flex flex-col gap-5">
            <input data-testid="register-username-input" value={username} onChange={(e) => setUsername(e.target.value)} placeholder="請輸入您的帳號" className={inputClass} />
            <input data-testid="register-email-input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="請輸入您的信箱" className={inputClass} />
            <input data-testid="register-password-input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="請輸入密碼" className={inputClass} />
            <input data-testid="register-confirm-input" type="password" value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} placeholder="請再次輸入密碼" className={inputClass} />
            <select data-testid="register-role-select" value={requestedRole} onChange={(e) => setRequestedRole(e.target.value)} className={inputClass}>
              {catalog.map((r) => (
                <option key={r.role} value={r.role}>
                  {r.display_name}（{r.role}）
                </option>
              ))}
            </select>
            {selectedCatalog && (
              <div className="text-xs text-slate-300">{selectedCatalog.features.join('、') || '此角色目前無預設功能旗標'}</div>
            )}
            <button data-testid="register-submit-button" type="submit" disabled={isSubmitting} className="w-full py-4 bg-gradient-to-r from-blue-600 to-indigo-600 text-white font-bold rounded-2xl disabled:opacity-50">
              {isSubmitting ? '送出中…' : '送出註冊申請'}
            </button>
          </form>
        )}

        {step === 'verify_email' && (
          <div className="flex flex-col gap-4 text-slate-200 text-sm">
            <p data-testid="verify-email-notice">請至信箱點驗證連結。驗證完成前不能登入。</p>
            <button data-testid="verify-email-back-button" type="button" onClick={() => setStep('signin')} className="text-blue-300">
              返回登入
            </button>
          </div>
        )}

        {step === 'challenge' && (
          <form onSubmit={handleChallenge} className="flex flex-col gap-5">
            {!useRecovery ? (
              <input data-testid="mfa-totp-input" value={totp} onChange={(e) => setTotp(e.target.value)} placeholder="請輸入六位數驗證碼" className={inputClass} />
            ) : (
              <input data-testid="mfa-recovery-input" value={recoveryCode} onChange={(e) => setRecoveryCode(e.target.value)} placeholder="請輸入一枚恢復碼" className={inputClass} />
            )}
            <button data-testid="mfa-submit-button" type="submit" disabled={isSubmitting} className="w-full py-4 bg-gradient-to-r from-blue-600 to-indigo-600 text-white font-bold rounded-2xl disabled:opacity-50">
              確認
            </button>
            <button data-testid="mfa-recovery-toggle" type="button" onClick={() => setUseRecovery(!useRecovery)} className="text-xs text-slate-400">
              {useRecovery ? '改用驗證器' : '改用恢復碼'}
            </button>
            <button data-testid="mfa-back-button" type="button" onClick={() => setStep('signin')} className="text-xs text-slate-400">
              返回重新登入
            </button>
          </form>
        )}

        {step === 'enroll' && (
          <form onSubmit={handleEnrollConfirm} className="flex flex-col gap-5">
            <p className="text-sm text-slate-300">請先在手機安裝驗證器 App，再掃描或複製密鑰，並輸入六位數確認。</p>
            <p data-testid="enroll-app-hint" className="text-xs text-slate-400 leading-relaxed">
              任何支援 TOTP 的驗證器都可以。建議安裝免費的 Google Authenticator 或 Microsoft Authenticator（App Store／Google Play 搜尋即可）。安裝後開啟 App，選擇掃描 QR Code；若無法掃描，可改為手動輸入下方密鑰。
            </p>
            {qrSrc ? (
              <img
                data-testid="enroll-qr"
                src={qrSrc}
                alt="驗證器 QR Code"
                className="mx-auto h-48 w-48 rounded-xl bg-white p-2"
              />
            ) : null}
            <code data-testid="enroll-secret" className="text-xs text-blue-200 break-all">{enrollSecret}</code>
            <code data-testid="enroll-otpauth" className="text-[11px] text-slate-400 break-all">{otpauthUrl}</code>
            <input data-testid="enroll-totp-input" value={totp} onChange={(e) => setTotp(e.target.value)} placeholder="請輸入六位數驗證碼" className={inputClass} />
            <button data-testid="enroll-confirm-button" type="submit" disabled={isSubmitting || !enrollSecret} className="w-full py-4 bg-gradient-to-r from-blue-600 to-indigo-600 text-white font-bold rounded-2xl disabled:opacity-50">
              確認綁定
            </button>
          </form>
        )}

        {step === 'recovery' && (
          <div className="flex flex-col gap-4">
            <p className="text-sm text-slate-300">請立即複製並保存這些恢復碼。離開此頁後無法再查看原文。</p>
            <ul data-testid="recovery-codes-list" className="text-sm text-slate-200 grid grid-cols-2 gap-2 select-all">
              {recoveryCodes.map((code) => (
                <li key={code} className="font-mono select-all">{code}</li>
              ))}
            </ul>
            <button
              data-testid="recovery-copy-button"
              type="button"
              onClick={() => void handleCopyRecoveryCodes()}
              className="w-full py-3 bg-slate-800 text-white font-bold rounded-2xl border border-slate-600"
            >
              {copiedRecovery ? '已複製全部恢復碼' : '複製全部恢復碼'}
            </button>
            <label className="text-sm text-slate-300 flex items-center gap-2">
              <input
                data-testid="recovery-saved-checkbox"
                type="checkbox"
                checked={savedCodes}
                onChange={(e) => setSavedCodes(e.target.checked)}
              />
              我已保存這些恢復碼
            </label>
            <button
              data-testid="recovery-continue-button"
              type="button"
              disabled={!savedCodes || isSubmitting}
              onClick={() => void handleRecoveryAck()}
              className="w-full py-4 bg-gradient-to-r from-blue-600 to-indigo-600 text-white font-bold rounded-2xl disabled:opacity-50"
            >
              繼續
            </button>
          </div>
        )}

        {step === 'bind_legacy' && (
          <form onSubmit={handleLegacyBind} className="flex flex-col gap-5">
            <p data-testid="legacy-bind-step" className="text-sm text-slate-300">步驟 {legacyStep}／3</p>
            <input data-testid="legacy-email-input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="請輸入您的信箱" className={inputClass} />
            <button data-testid="legacy-bind-button" type="submit" disabled={isSubmitting} className="w-full py-4 bg-gradient-to-r from-blue-600 to-indigo-600 text-white font-bold rounded-2xl disabled:opacity-50">
              寄出驗證信
            </button>
          </form>
        )}

        {step === 'complete_username' && (
          <form onSubmit={handleCompleteUsername} className="flex flex-col gap-5">
            <input data-testid="google-username-input" value={username} onChange={(e) => setUsername(e.target.value)} placeholder="請輸入您的帳號" className={inputClass} />
            <button data-testid="google-username-submit" type="submit" disabled={isSubmitting} className="w-full py-4 bg-gradient-to-r from-blue-600 to-indigo-600 text-white font-bold rounded-2xl disabled:opacity-50">
              完成帳號
            </button>
          </form>
        )}

        {step === 'forgot' && (
          <form onSubmit={handleForgot} className="flex flex-col gap-5">
            <input data-testid="forgot-email-input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="請輸入您的信箱" className={inputClass} />
            <button data-testid="forgot-submit-button" type="submit" disabled={isSubmitting} className="w-full py-4 bg-gradient-to-r from-blue-600 to-indigo-600 text-white font-bold rounded-2xl disabled:opacity-50">
              送出
            </button>
          </form>
        )}

        {step === 'reset' && (
          <form onSubmit={handleReset} className="flex flex-col gap-5">
            <input data-testid="reset-password-input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="請輸入新密碼" className={inputClass} />
            <input data-testid="reset-confirm-input" type="password" value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} placeholder="請再次輸入密碼" className={inputClass} />
            <button data-testid="reset-submit-button" type="submit" disabled={isSubmitting} className="w-full py-4 bg-gradient-to-r from-blue-600 to-indigo-600 text-white font-bold rounded-2xl disabled:opacity-50">
              更新密碼
            </button>
          </form>
        )}

        <div className="flex flex-col gap-3 border-t border-white/5 pt-4 text-center">
          {step === 'signin' && (
            <>
              <button data-testid="login-forgot-button" type="button" onClick={() => { setStep('forgot'); setError(null); setNotice(null); }} className="text-xs text-slate-400">
                忘記密碼
              </button>
              <button
                data-testid="login-legacy-toggle"
                type="button"
                onClick={() => setUseLegacyUsername(!useLegacyUsername)}
                className="text-xs text-slate-400"
              >
                {useLegacyUsername ? '改用信箱登入' : '舊帳號改用帳號登入'}
              </button>
              <button data-testid="login-register-toggle" type="button" onClick={() => { setStep('register'); setError(null); }} className="text-xs text-slate-400">
                沒有帳號？立即註冊新帳號
              </button>
            </>
          )}
          {step !== 'signin' && step !== 'recovery' && (
            <button data-testid="login-back-button" type="button" onClick={() => { setStep('signin'); setError(null); setNotice(null); }} className="text-xs text-slate-400">
              返回登入
            </button>
          )}

          {step === 'signin' && SHOW_DEMO_QUICK_USERS && (
            <>
              <button type="button" data-testid="login-demo-toggle" onClick={() => setShowHelper(!showHelper)} className="text-[11px] text-blue-400">
                {showHelper ? '隱藏測試帳號資訊 ▲' : '顯示 Persona 測試帳號資訊 ▼'}
              </button>
              {showHelper && (
                <div className="grid grid-cols-2 gap-2">
                  <button type="button" data-testid="login-demo-admin" onClick={() => { setUseLegacyUsername(true); setUsername('admin'); setPassword('admin123'); }} className="px-3 py-2 bg-slate-800 text-slate-300 text-[11px] rounded-lg">
                    admin（平台管理員）
                  </button>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
};
