import Link from "next/link";
import type { ReactNode } from "react";

import { getT } from "@/i18n/server";

type PageLayoutProps = {
  /** Controls on the right of the header, e.g. the period selector. */
  header?: ReactNode;
  /** Inner pages (Activity): "← Overview" on the left, the app name moves to the right. */
  showBackLink?: boolean;
  /** Page content, stacked under the header. */
  children?: ReactNode;
};

/** Frame of a page (design.md §4, §6 and §7): centered 960 px column, header, content blocks. */
export function PageLayout({ header, showBackLink = false, children }: PageLayoutProps) {
  const t = getT();
  const appName = <h1 className="text-base font-medium">{t("app.name")}</h1>;
  return (
    <div className="mx-auto flex max-w-[960px] flex-col gap-4 p-5">
      {/* flex-wrap: the controls go to a second line when the width is too small */}
      <header className="flex flex-wrap items-center justify-between gap-3">
        {showBackLink ? (
          <>
            {/* "/" without parameters: the default period (browser Back keeps the original one) */}
            <Link href="/" className="text-[13px] text-secondary">
              {t("nav.backToOverview")}
            </Link>
            {appName}
          </>
        ) : (
          <>
            {appName}
            {header}
          </>
        )}
      </header>
      <main className="flex flex-col gap-4">{children}</main>
    </div>
  );
}
