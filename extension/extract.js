function huntRoot() {
  return (
    document.querySelector(".jobs-search__job-details") ||
    document.querySelector(".scaffold-layout__detail") ||
    document.querySelector(".job-view-layout") ||
    document.querySelector(".jobs-details") ||
    document.querySelector("main") ||
    document
  );
}

function huntText(sel, root) {
  const el = (root || document).querySelector(sel);
  return huntCleanText(el ? el.innerText : "");
}

function huntCleanText(value) {
  return String(value || "")
    .replace(/\u00a0/g, " ")
    .replace(/[ \t]+/g, " ")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

function huntFirst(sels, root) {
  for (const sel of sels) {
    const t = huntText(sel, root);
    if (t) return t;
  }
  return "";
}

function huntSlugName(slug) {
  return decodeURIComponent(slug || "")
    .replace(/-/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase())
    .trim();
}

function huntIsJunkCompany(name) {
  const n = (name || "").trim().toLowerCase();
  return (
    !n ||
    n === "linkedin" ||
    n === "naukri" ||
    n === "indeed" ||
    /^(follow|see all|view jobs|about|life|people|insights|jobs|company)$/i.test(n)
  );
}

function huntCompanyFromLinks(root) {
  const scopes = [root, document.querySelector(".jobs-search__job-details"), document].filter(Boolean);
  for (const scope of scopes) {
    const links = [...(scope.querySelectorAll?.("a[href*='/company/']") || [])];
    for (const a of links) {
      const href = a.getAttribute("href") || "";
      if (/\/company\/(unavailable|admin)\b/i.test(href)) continue;
      const label = huntCleanText(a.innerText || a.getAttribute("aria-label") || "");
      if (huntIsJunkCompany(label) || label.length > 80) continue;
      const slug = (href.match(/\/company\/([^/?#]+)/i) || [])[1] || "";
      return { name: label, url: a.href, slug };
    }
    for (const a of links) {
      const slug = ((a.getAttribute("href") || "").match(/\/company\/([^/?#]+)/i) || [])[1] || "";
      if (slug && !/^(unavailable|admin)$/i.test(slug)) {
        return { name: huntSlugName(slug), url: a.href, slug };
      }
    }
  }
  return null;
}

function huntFromDocTitle() {
  const raw = document.title.replace(/\s*\|\s*LinkedIn.*$/i, "").trim();
  const dash = raw.match(/^(.+?)\s+[-–]\s+(.+)$/);
  if (dash && !huntIsJunkCompany(dash[2])) {
    return { title: dash[1].trim(), company: dash[2].replace(/\s+hiring.*$/i, "").trim() };
  }
  const parts = raw.split(/\s*\|\s*/).map((s) => s.trim()).filter(Boolean);
  if (parts.length >= 2 && !huntIsJunkCompany(parts[1])) {
    return { title: parts[0], company: parts[1] };
  }
  const hiring = raw.match(/^(.+?)\s+hiring\s+(.+?)(?:\s+in\s+(.+))?$/i);
  if (hiring && !huntIsJunkCompany(hiring[1])) {
    return { company: hiring[1].trim(), title: hiring[2].trim(), location: (hiring[3] || "").trim() };
  }
  return null;
}

function huntJobUrl() {
  const titleLink =
    document.querySelector(".job-details-jobs-unified-top-card__job-title a[href*='/jobs/view/']") ||
    document.querySelector("h1 a[href*='/jobs/view/']") ||
    document.querySelector(".jobs-search__job-details a[href*='/jobs/view/']");
  const href = titleLink?.href || "";
  const fromHref = href.match(/\/jobs\/view\/(?:[^/]*-)?(\d+)/);
  if (fromHref) return `https://www.linkedin.com/jobs/view/${fromHref[1]}`;
  const currentId = new URLSearchParams(location.search).get("currentJobId");
  if (currentId) return `https://www.linkedin.com/jobs/view/${currentId}`;
  const pathId = location.pathname.match(/\/jobs\/view\/(?:[^/]*-)?(\d+)/);
  if (pathId) return `https://www.linkedin.com/jobs/view/${pathId[1]}`;
  return location.href.split("#")[0];
}

function huntCleanLocation(value) {
  const parts = huntCleanText(value)
    .split(/\s*[·•|]\s+/)
    .map((p) => p.trim())
    .filter(Boolean);
  if (!parts.length) return "";
  const skip = /applicant|ago|promoted|reposted|connection|easy apply|be an early|see more|alumni|clicked|viewed/i;
  const place = [];
  let workplace = "";
  for (const part of parts) {
    if (skip.test(part)) continue;
    if (/^(on-?site|hybrid|remote)$/i.test(part)) {
      workplace = part;
      continue;
    }
    if (part.length < 90) place.push(part);
  }
  const loc = place[0] || "";
  return workplace ? (loc ? `${loc} · ${workplace}` : workplace) : loc;
}

function huntCompanyAbout(root) {
  const box =
    root.querySelector?.(".jobs-company") ||
    root.querySelector?.("[class*='jobs-company']") ||
    document.querySelector(".jobs-company") ||
    document.querySelector("[class*='jobs-company__box']");
  if (!box) return {};
  const text = huntCleanText(box.innerText);
  const info = {};
  const industry = text.match(
    /(?:^|\n)([A-Z][^\n]{2,60})\n(?:[\d,.]+[+]?\s*employees|[\d,.]+\s*followers)/
  );
  if (industry && !/about the company|see more|show more|follow/i.test(industry[1])) {
    info.industry = industry[1].trim();
  }
  const size = text.match(/([\d,.]+[+]?\s*employees(?:\s*[·•]\s*[\d,.]+\s*followers)?)/i);
  if (size) info.size = size[1].replace(/\s+/g, " ").trim();
  const hq = text.match(/headquarters[:\s]+([^\n·•|]+)/i);
  if (hq) info.headquarters = hq[1].trim();
  const about =
    huntText(".jobs-company__company-description", box) ||
    huntText("[class*='company-description']", box);
  if (about) info.about = about.replace(/\s*Show more.*$/i, "").slice(0, 1200);
  const site = box.querySelector?.("a[href*='/company/']");
  if (site) info.url = site.href;
  return info;
}

function huntJsonLd() {
  for (const node of document.querySelectorAll('script[type="application/ld+json"]')) {
    try {
      const data = JSON.parse(node.textContent || "null");
      const blocks = Array.isArray(data) ? data : [data];
      for (const block of blocks) {
        if (!block || block["@type"] !== "JobPosting") continue;
        const org = block.hiringOrganization || {};
        const loc = Array.isArray(block.jobLocation) ? block.jobLocation[0] : block.jobLocation || {};
        const addr = loc.address || {};
        const place = [addr.addressLocality, addr.addressRegion, addr.addressCountry].filter(Boolean).join(", ");
        return {
          title: block.title || "",
          company: org.name || "",
          location: place,
          description: huntCleanText(String(block.description || "").replace(/<[^>]+>/g, " ")),
        };
      }
    } catch {
      /* ignore broken JSON-LD */
    }
  }
  return null;
}

function huntCompany(root) {
  const named = huntFirst(
    [
      ".job-details-jobs-unified-top-card__company-name a",
      "a.job-details-jobs-unified-top-card__company-name",
      ".job-details-jobs-unified-top-card__company-name",
      "[class*='jobs-unified-top-card__company-name'] a",
      "[class*='jobs-unified-top-card__company-name']",
      ".jobs-unified-top-card__company-name a",
      ".jobs-unified-top-card__company-name",
      ".topcard__org-name-link",
      ".top-card-layout__card .topcard__flavor a",
      "a[data-control-name='jobdetails_topcard_orgname']",
    ],
    root
  );
  if (!huntIsJunkCompany(named)) return named.replace(/^at\s+/i, "").trim();
  const fromLink = huntCompanyFromLinks(root);
  if (fromLink?.name) return fromLink.name;
  const img = root.querySelector?.("img.evi-image[alt], img[alt*='logo' i]");
  const alt = (img?.getAttribute("alt") || "").replace(/logo/i, "").trim();
  return huntIsJunkCompany(alt) ? "" : alt;
}

function huntExtractJob() {
  const host = location.hostname.replace(/^www\./, "");
  const root = huntRoot();
  const ld = huntJsonLd();
  const titled = huntFromDocTitle();
  let title = "";
  let company = "";
  let locationText = "";
  let description = "";
  const companyInfo = {};

  if (host.endsWith("linkedin.com")) {
    title = huntFirst(
      [
        ".job-details-jobs-unified-top-card__job-title h1",
        ".job-details-jobs-unified-top-card__job-title a",
        "h1.job-details-jobs-unified-top-card__job-title",
        ".job-details-jobs-unified-top-card__job-title",
        "[class*='jobs-unified-top-card__job-title']",
        ".jobs-unified-top-card__job-title",
        "h1.t-24",
        "h1",
      ],
      root
    );
    company = huntCompany(root);
    locationText = huntCleanLocation(
      huntFirst(
        [
          ".job-details-jobs-unified-top-card__primary-description-container",
          ".job-details-jobs-unified-top-card__tertiary-description-container",
          ".job-details-jobs-unified-top-card__bullet",
          "[class*='top-card__primary-description']",
          ".jobs-unified-top-card__bullet",
          ".jobs-unified-top-card__workplace-type",
          ".topcard__flavor--bullet",
        ],
        root
      )
    );
    description = huntFirst(
      ["#job-details", ".jobs-description__content", ".jobs-box__html-content", ".jobs-description"],
      root
    );
    Object.assign(companyInfo, huntCompanyAbout(root));
    const fromLink = huntCompanyFromLinks(root);
    if (fromLink?.url) companyInfo.url = companyInfo.url || fromLink.url;
    if (fromLink?.name && huntIsJunkCompany(company)) company = fromLink.name;
  } else if (host.endsWith("naukri.com")) {
    title = huntFirst(["h1.jd-header-title", ".styles_jd-header-title__HZwzK", "h1"]);
    company = huntFirst([".jd-header-comp-name a", ".jd-header-comp-name", ".styles_jd-header-comp-name__MvqAI"]);
    locationText = huntFirst([".loc", ".styles_jhc__location__HYgVl"]);
    description = huntFirst([".dang-inner-html", ".styles_JDC__dang-inner-html__h0K4t", ".job-desc"]);
  } else if (host.endsWith("internshala.com")) {
    title = huntFirst([".heading_4_5.profile", "h1"]);
    company = huntFirst([".heading_6.company_name", ".company-name"]);
    locationText = huntFirst(["#location_names", ".location_names"]);
    description = huntFirst([".internship_details", ".detail_view"]);
  } else {
    title = huntFirst(["h1", "h1.job__title", ".job__title"]);
    company = huntFirst([".company-name", ".app-title"]);
    description = huntFirst(["#content", ".job__description", "main"]);
  }

  if (ld) {
    title = title || ld.title;
    company = huntIsJunkCompany(company) ? ld.company : company;
    locationText = locationText || huntCleanLocation(ld.location);
    description = description || ld.description;
  }
  if (titled) {
    title = title || titled.title || "";
    company = huntIsJunkCompany(company) ? titled.company || "" : company;
    locationText = locationText || titled.location || "";
  }

  title = title.replace(/\s+\|\s+LinkedIn.*$/i, "").replace(/^About the job\n/i, "").trim();
  if (huntIsJunkCompany(company)) company = "";
  if (company) companyInfo.name = companyInfo.name || company;
  if (!description) {
    const main = root !== document ? root : document.querySelector("main") || document.body;
    description = huntCleanText(main.innerText || "").slice(0, 8000);
  }
  description = description.replace(/^\s*About the job\s*/i, "").replace(/\s*Show more\s*$/i, "");

  return {
    url: host.endsWith("linkedin.com") ? huntJobUrl() : location.href.split("#")[0],
    title,
    company,
    location: locationText,
    description: description.slice(0, 8000),
    host,
    company_info: companyInfo,
  };
}

function huntLooksLikeLogin(job) {
  const blob = `${job.title} ${job.company}`.toLowerCase();
  return /sign in|log in|linkedin login|join now/.test(blob) || !job.title;
}
