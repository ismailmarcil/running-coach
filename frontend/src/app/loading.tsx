// Shown by Next while the page waits for the API (design.md §6): the frame and the header
// stay in place, a discreet text replaces the content.

import { PageLayout } from "@/components/layout/PageLayout";
import { StateMessage } from "@/components/ui/StateMessage";
import { getT } from "@/i18n/server";

export default function Loading() {
  const t = getT();
  return (
    // A loading.tsx gets no searchParams: the links have no period while loading (the default
    // one), then the page replaces them with the ones that keep the URL's period.
    <PageLayout nav={{ active: "overview", periodQuery: "" }}>
      <StateMessage message={t("state.loading")} />
    </PageLayout>
  );
}
