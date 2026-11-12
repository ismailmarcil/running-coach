import Link from "next/link";
import type { ReactNode } from "react";

import { getT } from "@/i18n/server";

type PageLayoutProps = {
  /** Controls on the right of the header: the type filter, then the period selector. */
  header?: ReactNode;
  /**
   * Inner pages (Activity): target of "← Overview", shown on the left; the app name moves to
   * the right. Absent: the Overview itself (app name on the left, `header` on the right).
   */
  backHref?: string;
  /** Page content, stacked under the header. */
  children?: ReactNode;
};

/** Frame of a page (design.md §4, §6 and §7): centered 960 px column, header, content blocks. */
export function PageLayout({ header, backHref, children }: PageLayoutProps) {
  const t = getT();
  const appName = <h1 className="text-base font-medium">{t("app.name")}</h1>;
  return (
    <div className="mx-auto flex max-w-[960px] flex-col gap-4 p-5">
      {/* flex-wrap: the controls go to a second line when the width is too small */}
      <header className="flex flex-wrap items-center justify-between gap-3">
        {backHref !== undefined ? (
          <>
            <Link href={backHref} className="text-[13px] text-secondary">
              {t("nav.backToOverview")}
            </Link>
            {appName}
          </>
        ) : (
          <>
            {appName}
            {/* One block on the right, whatever the number of controls; they wrap if needed */}
            <div className="flex flex-wrap items-center gap-2">{header}</div>
          </>
        )}
      </header>
      <main className="flex flex-col gap-4">{children}</main>
    </div>
  );
}
