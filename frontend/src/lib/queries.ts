import { api, errorCode } from './api/client';

/** Query keys and loaders shared by the project pages (TanStack Query). */
export const keys = {
  messages: (projectId: string) => ['project', projectId, 'messages'] as const,
  panel: (projectId: string) => ['project', projectId, 'panel'] as const,
  packages: (projectId: string) => ['project', projectId, 'packages'] as const,
  package: (packageId: string, version: number | null) => ['package', packageId, version ?? 'latest'] as const,
  versions: (packageId: string) => ['package', packageId, 'versions'] as const,
};

/** While the agent works, pages poll for the end of its answer this often. */
export const WORKING_POLL_MS = 3000;

export async function loadMessages(projectId: string) {
  const { data, error } = await api.GET('/api/projects/{project_id}/messages', { params: { path: { project_id: projectId } } });
  if (!data) throw new Error(errorCode(error));
  return data;
}

export async function loadPanel(projectId: string) {
  const { data, error } = await api.GET('/api/projects/{project_id}/panel', { params: { path: { project_id: projectId } } });
  if (!data) throw new Error(errorCode(error));
  return data;
}

export async function loadPackages(projectId: string) {
  const { data, error } = await api.GET('/api/projects/{project_id}/packages', { params: { path: { project_id: projectId } } });
  if (!data) throw new Error(errorCode(error));
  return data.items;
}

export async function loadPackage(packageId: string, version: number | null) {
  const { data, error } = await api.GET('/api/packages/{package_id}', {
    params: { path: { package_id: packageId }, query: version === null ? {} : { version } },
  });
  if (!data) throw new Error(errorCode(error));
  return data;
}

export async function loadVersions(packageId: string) {
  const { data, error } = await api.GET('/api/packages/{package_id}/versions', { params: { path: { package_id: packageId } } });
  if (!data) throw new Error(errorCode(error));
  return data.items;
}
