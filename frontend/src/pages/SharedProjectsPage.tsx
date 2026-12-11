import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../context/auth-context';
import { createFanoutQueue, FanoutCancelled } from '../projects/fanoutQueue';
import { ProjectShareControls } from '../projects/ProjectShareControls';
import {
  ApiError,
  listSharedProjects,
  listSystems,
  type ProjectOut,
  type SystemOut,
} from '../projects/projectsApi';

type Status = 'loading' | 'ready' | 'empty' | 'error' | 'forbidden';
type RowSystems = SystemOut[] | 'failed';

function formatDate(value: string | null | undefined): string {
  if (!value) return '';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return '';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export const SharedProjectsPage: React.FC = () => {
  const { token, user, can } = useAuth();
  const canEdit = can('K2', 'edit');
  const [status, setStatus] = useState<Status>('loading');
  const [projects, setProjects] = useState<ProjectOut[]>([]);
  const [systemsByProject, setSystemsByProject] = useState<Map<number, RowSystems>>(() => new Map());
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    const queue = createFanoutQueue();
    listSharedProjects(token)
      .then((list) => {
        if (cancelled) return;
        setProjects(list);
        setSystemsByProject(new Map());
        setStatus(list.length === 0 ? 'empty' : 'ready');
        for (const project of [...list].sort((a, b) => a.id - b.id)) {
          queue
            .enqueue(() => listSystems(token, project.id))
            .then((systems) => {
              if (cancelled) return;
              setSystemsByProject((prev) => new Map(prev).set(project.id, systems));
            })
            .catch((err: unknown) => {
              if (cancelled || err instanceof FanoutCancelled) return;
              setSystemsByProject((prev) => new Map(prev).set(project.id, 'failed'));
            });
        }
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setProjects([]);
        setStatus(err instanceof ApiError && err.status === 403 ? 'forbidden' : 'error');
      });
    return () => {
      cancelled = true;
      queue.cancel();
    };
  }, [token, reloadKey]);

  const reload = () => setReloadKey((key) => key + 1);

  return (
    <div className="p-6" data-testid="shared-projects-page">
      <h1 className="text-xl font-bold text-gray-900">共享專案</h1>
      {status === 'loading' && <p className="mt-4 text-sm text-gray-600">正在載入共享專案</p>}
      {status === 'empty' && (
        <div className="mt-4 max-w-xl rounded-xl border border-gray-100 p-6" data-testid="shared-projects-empty">
          <p className="text-sm text-gray-700">目前沒有被分享的專案</p>
          <Link to="/projects" className="mt-3 inline-block text-sm font-bold text-brand-700 hover:underline">
            前往我的專案
          </Link>
        </div>
      )}
      {status === 'error' && (
        <div className="mt-4 rounded-xl border border-red-100 bg-red-50 p-4" data-testid="shared-projects-error">
          <p className="text-sm font-bold text-red-800">讀不到共享專案。這不是「沒有被分享的專案」。</p>
          <button type="button" className="mt-2 rounded-xl border border-red-200 bg-white px-3 py-1.5 text-sm font-bold text-red-800" onClick={reload}>
            重試
          </button>
        </div>
      )}
      {status === 'forbidden' && (
        <p className="mt-4 text-sm text-gray-800" data-testid="shared-projects-forbidden">
          沒有檢視專案的權限
        </p>
      )}
      {status === 'ready' && (
        <ul data-testid="shared-project-list" className="mt-4 space-y-2">
          {projects.map((project) => {
            const systems = systemsByProject.get(project.id);
            let count = '';
            let second = '載入系統中…';
            let state: 'loading' | 'ok' | 'failed' = 'loading';
            if (systems === 'failed') {
              state = 'failed';
              second = '系統清單讀取失敗';
            } else if (systems) {
              state = 'ok';
              count = `${systems.length} 個系統`;
              second = systems.length === 0 ? '尚無系統' : systems.map((system) => system.name).join(' / ');
            }
            const created = formatDate(project.created_at);
            return (
              <li
                key={project.id}
                data-testid={`shared-project-row-${project.id}`}
                className="flex items-center justify-between gap-3 rounded-xl border border-gray-100 p-4"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
                    <span className="max-w-xs truncate font-bold text-gray-900" title={project.name}>
                      {project.name}
                    </span>
                    {count && (
                      <span data-testid={`shared-project-count-${project.id}`} className="text-sm text-gray-600">
                        {count}
                      </span>
                    )}
                    {created && <span className="text-sm text-gray-500">建立於 {created}</span>}
                    {!canEdit && <span className="text-sm text-gray-500">只能檢視</span>}
                  </div>
                  <p
                    data-testid={`shared-project-systems-${project.id}`}
                    data-state={state}
                    className={`mt-1 text-sm ${state === 'failed' ? 'text-red-700' : 'text-gray-600'}`}
                  >
                    {second}
                  </p>
                  {token && (
                    <ProjectShareControls
                      token={token}
                      project={project}
                      canShare={canEdit}
                      canDelete={
                        user?.role === 'Platform_Admin' ||
                        (user?.id !== undefined && user.id === project.owner_user_id)
                      }
                      onRefresh={reload}
                    />
                  )}
                </div>
                <Link
                  to={`/projects/${project.id}?tab=overview`}
                  data-testid={`shared-project-open-${project.id}`}
                  aria-label={`開啟專案 ${project.name}`}
                  className="rounded-xl px-3 py-2 text-sm font-bold text-brand-700 hover:bg-brand-50"
                >
                  <span aria-hidden="true">&gt;</span>
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
};
