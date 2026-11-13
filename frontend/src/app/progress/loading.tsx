// Shown by Next while the Progress page waits for the API: the frame and the header stay in
// place, a discreet text replaces the content. Without this file, the root app/loading.tsx
// would be used, without the "Overview · Progress" links.

import { PageLayout } from "@/components/layout/PageLayout";
import { StateMessage } from "@/components/ui/StateMessage";
import { getT } from "@/i18n/server";

export default function Loading() {
  const t = getT();
  return (
    // A loading.tsx gets no searchParams: the links have no period while loading (the default
    // one), then the page replaces them with the ones that keep the URL's period.
    <PageLayout nav={{ active: "progress", periodQuery: "" }}>
      <StateMessage message={t("state.loading")} />
    </PageLayout>
  );
}
