import Link from "next/link";
import type { ReactNode } from "react";

import { pageHref, type TopPage } from "@/domain/query-string";
import { getT } from "@/i18n/server";

/** The "Overview · Progress" links, in display order, with their text. */
const NAV_PAGES = [
  { page: "overview", key: "nav.overview" },
  { page: "progress", key: "nav.progress" },
] as const;

type PageLayoutProps = {
  /** Controls on the right of the header: the period selector, the Overview's type filter. */
  header?: ReactNode;
  /**
   * Top pages (Overview, Progress): the page shown, and the query the links keep: the
   * period only ("period=12W"), never the filters, which belong to each page.
   */
  nav?: { active: TopPage; periodQuery: string };
  /**
   * Inner pages (Activity): target of the "←" link, and the page it returns to (its text:
   * "← Overview" or "← Progress"). Shown on the left; the app name moves to the right.
   */
  back?: { page: TopPage; href: string };
  /** Page content, stacked under the header. */
  children?: ReactNode;
};

/** Frame of a page (design.md §4, §6 and §7): centered 960 px column, header, content blocks. */
export function PageLayout({ header, nav, back, children }: PageLayoutProps) {
  const t = getT();
  const appName = <h1 className="text-base font-medium">{t("app.name")}</h1>;
  return (
    <div className="mx-auto flex max-w-[960px] flex-col gap-4 p-5">
      {/* flex-wrap: the controls go to a second line when the width is too small */}
      <header className="flex flex-wrap items-center justify-between gap-3">
        {back !== undefined ? (
          <>
            <Link href={back.href} className="text-[13px] text-secondary">
              {t(back.page === "progress" ? "nav.backToProgress" : "nav.backToOverview")}
            </Link>
            {appName}
          </>
        ) : (
          <>
            {/* items-baseline: the 13 px links sit on the same line as the 16 px app name */}
            <div className="flex items-baseline gap-4">
              <div className="mr-2">{appName}</div>
              {nav !== undefined && (
                <nav aria-label={t("nav.label")} className="flex items-baseline gap-4">
                  {NAV_PAGES.map(({ page, key }) => {
                    const active = page === nav.active;
                    return (
                      <Link
                        key={page}
                        href={pageHref(page, nav.periodQuery)}
                        // aria-current: screen readers announce the page shown
                        aria-current={active ? "page" : undefined}
                        className={`text-[13px] ${active ? "font-medium text-text" : "text-secondary"}`}
                      >
                        {t(key)}
                      </Link>
                    );
                  })}
                </nav>
              )}
            </div>
            {/* One block on the right, whatever the number of controls; they wrap if needed */}
            <div className="flex flex-wrap items-center gap-2">{header}</div>
          </>
        )}
      </header>
      <main className="flex flex-col gap-4">{children}</main>
    </div>
  );
}
