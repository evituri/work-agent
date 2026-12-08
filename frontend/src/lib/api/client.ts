import createClient from 'openapi-fetch';
import type { components, paths } from './schema';

export type User = components['schemas']['UserOut'];
export type WhitelistEntry = components['schemas']['WhitelistEntryOut'];
export type ApiErrorBody = components['schemas']['ErrorResponse'];
export type Project = components['schemas']['ProjectOut'];
export type Panel = components['schemas']['PanelOut'];
export type Fact = components['schemas']['FactOut'];
export type FactSource = Fact['source'];
export type ChatMessage = components['schemas']['MessageOut'];
export type PackageSummary = components['schemas']['PackageSummary'];
export type Package = components['schemas']['PackageOut'];
export type PackageVersion = components['schemas']['VersionOut'];
export type Photo = components['schemas']['PhotoOut'];

/** Browser API client: same origin, Next.js forwards /api to the backend. */
export const api = createClient<paths>({
  baseUrl: typeof window === 'undefined' ? '' : window.location.origin,
  credentials: 'same-origin',
  // Looked up on every call rather than captured once, so wrappers of fetch (e.g. MSW) apply.
  fetch: (request) => globalThis.fetch(request),
});

/** The error code of a failed call, or `unknown_error`. */
export function errorCode(error: unknown): string {
  const code = (error as ApiErrorBody | undefined)?.error?.code;
  return typeof code === 'string' ? code : 'unknown_error';
}

/** Field errors of a `validation_error`. */
export function fieldErrors(error: unknown): { field: string; code: string }[] {
  const fields = (error as ApiErrorBody | undefined)?.error?.details?.fields;
  return Array.isArray(fields) ? (fields as { field: string; code: string }[]) : [];
}
