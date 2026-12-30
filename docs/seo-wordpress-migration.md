# SEO and WordPress Theme Migration Notes

## Purpose
This document records the SEO implementation decisions for the eventual standalone WordPress theme. The current GitHub Pages site remains the working reference until the WordPress migration is explicitly started.

## Current site SEO contract
- Primary language: Japanese (`ja-JP`); canonical URLs use the production site origin.
- Keep one unique `<title>`, meta description, canonical URL, and one visible H1 per indexable page.
- Keep Open Graph and Twitter metadata aligned with the page title and description.
- Keep internal links relative where practical so the content can move to a new domain.
- Do not fabricate fixtures, scores, broadcast rights, free viewing availability, or service terms.
- Display schedules and confirmed final results only. Do not show live/in-progress scores.
- No match-data API. Any future collection must respect source terms and robots rules, preserve the previous valid dataset when collection fails, and record source/update status.

## Structured data plan
- Homepage: `Organization` and `WebSite`.
- Content pages: `WebPage` plus `BreadcrumbList`.
- FAQ pages: `FAQPage` only when the same questions and answers are visibly present to visitors.
- Do not use `SportsEvent`, `BroadcastEvent`, `Offer`, or service availability markup until the underlying event, rights, price, and availability data are verified and current.
- Structured data must describe visible page content. Validate JSON-LD syntax after edits; structured data does not guarantee enhanced search results.

## WordPress theme architecture
Suggested theme layout:
- `style.css`: theme header and global theme styles.
- `functions.php`: enqueue CSS/JS, theme supports, menus, schema helpers, and safe asset URL handling.
- `header.php` / `footer.php`: shared site shell and navigation.
- `front-page.php`: homepage.
- `page-matches.php` and `page-results.php`: schedule and confirmed-results views.
- `page-free-viewing.php`, `page-services.php`, and `page-watch-guide.php`: viewing guidance.
- `page-leagues.php` plus reusable league templates or a league custom post type for competition pages.
- `template-parts/seo/structured-data.php`: centralized JSON-LD output.
- `template-parts/content/...`: reusable content sections.
- `assets/css/ and assets/js/`: front-end assets.

## WordPress SEO implementation rules
1. Generate canonical URLs using WordPress permalink functions; do not hardcode the GitHub Pages domain.
2. Generate titles and descriptions from page-specific fields or the SEO plugin selected at migration time; avoid duplicate output from both the theme and an SEO plugin.
3. Use WordPress's native sitemap or the chosen SEO plugin sitemap. Do not maintain a competing hardcoded sitemap.
4. Generate breadcrumbs from the current page hierarchy and actual permalink.
5. Output FAQ schema only from visible FAQ blocks; keep the visible copy and JSON-LD data in one source to prevent drift.
6. Use semantic templates and accessible headings. Keep one H1 per page.
7. Preserve relative internal relationships between schedule, results, leagues, free viewing, services, and watch-guide pages.
8. Keep match collection logic separate from presentation. Prefer a small companion plugin or service layer for scheduled collection, data validation, last-known-good retention, and logs; the theme should render stored data only.

## Migration checklist
- Map each current HTML page to a WordPress page/template before importing content.
- Convert repeated header/footer and sidebars into shared template parts.
- Move page-specific SEO title/description into editable page metadata.
- Convert league pages to reusable templates while retaining unique Japanese copy.
- Rebuild the schedule/results views against stored verified data, not hardcoded demo content.
- Recreate the sitemap, canonical tags, breadcrumbs, and JSON-LD on the WordPress domain.
- Test redirects from old GitHub Pages URLs after the final domain is selected.
- Run HTML, accessibility, mobile, structured-data, and internal-link checks before launch.

## Deliberately deferred
Google Search Console registration, ownership verification, sitemap submission, and index coverage review are deferred to a later stage as requested.
