// Shown by Next while the Activity page waits for the API (design.md §7): the frame and the
// back link stay in place, a discreet text replaces the content. Without this file, the
// root app/loading.tsx would be used, without the back link.

import { PageLayout } from "@/components/layout/PageLayout";
import { StateMessage } from "@/components/ui/StateMessage";
import { getT } from "@/i18n/server";

export default function Loading() {
  const t = getT();
  return (
    <PageLayout showBackLink>
      <StateMessage message={t("state.loading")} />
    </PageLayout>
  );
}
