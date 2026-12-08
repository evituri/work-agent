import createClient from 'openapi-fetch';
import { cookies } from 'next/headers';
import type { paths } from './schema';
import type { User } from './client';

const backendUrl = process.env.BACKEND_URL ?? 'http://backend:8000';

/** API client for server components: talks to the backend directly, with the user's cookie. */
export async function serverApi() {
  const cookie = (await cookies()).toString();
  return createClient<paths>({ baseUrl: backendUrl, headers: cookie ? { cookie } : {}, cache: 'no-store' });
}

/** True if the project is in the user's own project list. An admin who opens someone else's
 *  project gets false and sees it read only. */
export async function isOwnProject(projectId: string): Promise<boolean> {
  const api = await serverApi();
  const { data } = await api.GET('/api/projects');
  return Boolean(data?.items.some((p) => p.id === projectId));
}

/** The logged-in user, or null. */
export async function getMe(): Promise<User | null> {
  const api = await serverApi();
  const { data } = await api.GET('/api/me');
  return data ?? null;
}
