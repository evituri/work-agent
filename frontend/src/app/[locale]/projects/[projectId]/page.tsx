import { notFound } from 'next/navigation';
import { ProjectWorkspace } from '@/components/project-workspace';
import { isOwnProject, serverApi } from '@/lib/api/server';
import { requireUser } from '@/lib/auth';

type Props = { params: Promise<{ locale: string; projectId: string }> };

export default async function ProjectPage({ params }: Props) {
  const { locale, projectId } = await params;
  await requireUser(locale, `/projects/${projectId}`);
  const { data: project } = await (await serverApi()).GET('/api/projects/{project_id}', {
    params: { path: { project_id: projectId } },
  });
  if (!project) notFound();
  // Only the owner chats; an admin who opens someone else's project reads only.
  return <ProjectWorkspace project={project} readOnly={!(await isOwnProject(project.id))} />;
}
