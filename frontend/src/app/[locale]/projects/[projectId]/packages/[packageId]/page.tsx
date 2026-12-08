import { notFound } from 'next/navigation';
import { PackageDocument } from '@/components/package-document';
import { isOwnProject, serverApi } from '@/lib/api/server';
import { requireUser } from '@/lib/auth';

type Props = { params: Promise<{ locale: string; projectId: string; packageId: string }> };

export default async function PackagePage({ params }: Props) {
  const { locale, projectId, packageId } = await params;
  await requireUser(locale, `/projects/${projectId}/packages/${packageId}`);
  const api = await serverApi();
  const [{ data: project }, { data: pkg }] = await Promise.all([
    api.GET('/api/projects/{project_id}', { params: { path: { project_id: projectId } } }),
    api.GET('/api/packages/{package_id}', { params: { path: { package_id: packageId } } }),
  ]);
  if (!project || !pkg || pkg.project_id !== project.id) notFound();
  // Only the owner edits; an admin who opens someone else's project reads only.
  const canEdit = await isOwnProject(project.id);
  return <PackageDocument project={project} packageId={pkg.id} canEdit={canEdit} />;
}

