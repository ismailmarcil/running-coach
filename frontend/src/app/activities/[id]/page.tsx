import { notFound } from "next/navigation";

import { PageLayout } from "@/components/layout/PageLayout";
import { getActivity } from "@/services/activities.service";

/**
 * Activity page (route "/activities/[id]"), a server component. Orchestration only:
 * URL id -> data (service) -> display. Scaffold: shows the API response as raw JSON,
 * replaced by the real components once the page is designed.
 */
export default async function ActivityPage({ params }: PageProps<"/activities/[id]">) {
  const { id } = await params;
  const detail = await getActivity(id);
  if (detail === null) {
    notFound(); // stops here and renders app/not-found.tsx
  }

  return (
    <PageLayout>
      <pre className="overflow-x-auto text-xs">{JSON.stringify(detail, null, 2)}</pre>
    </PageLayout>
  );
}
