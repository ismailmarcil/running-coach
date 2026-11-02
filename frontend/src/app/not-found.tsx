// Shown by Next for an unknown URL, or when a page calls notFound() (e.g. an unknown run).
// Same frame as error.tsx, but a server component: nothing reacts to the user here.

import { PageLayout } from "@/components/layout/PageLayout";
import { Card } from "@/components/ui/Card";
import { StateMessage } from "@/components/ui/StateMessage";
import { getT } from "@/i18n/server";

export default function NotFound() {
  const t = getT();
  return (
    <PageLayout>
      <Card className="px-3.5 py-3">
        <StateMessage message={t("error.notFound")} />
      </Card>
    </PageLayout>
  );
}
