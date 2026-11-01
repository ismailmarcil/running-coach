"use client"; // required by Next: an error boundary is a client component

// Shown by Next when the page throws (design.md §6). Next hides the details of server
// errors from the browser, so the message covers the only real case: the API cannot be
// reached. No retry button in V1: start the API, then reload the page.

import { PageLayout } from "@/components/layout/PageLayout";
import { Card } from "@/components/ui/Card";
import { StateMessage } from "@/components/ui/StateMessage";
import { useT } from "@/hooks/useT";

export default function ErrorPage() {
  const t = useT();
  return (
    <PageLayout>
      <Card className="px-3.5 py-3">
        <StateMessage message={t("error.api")} />
      </Card>
    </PageLayout>
  );
}
