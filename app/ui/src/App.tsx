import { useCallback, useEffect, useMemo, useState } from "react";
import {
  api,
  type ArtifactItem,
  type Catalog,
  type DiscoverReport,
  type EditEvent,
  type Exchange,
  type Product,
  type Session,
  type SessionDetail,
} from "./api";
import { ChatProse } from "./ChatProse";

type AppMode = "browse" | "bind";
type SourceTab = "sessions" | "workspaces" | "products";
type ThemeMode = "light" | "dark";

const THEME_KEY = "session-vault-theme";

function readTheme(): ThemeMode {
  try {
    const stored = localStorage.getItem(THEME_KEY);
    if (stored === "light" || stored === "dark") return stored;
  } catch {
    /* ignore */
  }
  return "dark";
}

function applyTheme(theme: ThemeMode) {
  document.documentElement.setAttribute("data-theme", theme);
}

export default function App() {
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  const [theme, setTheme] = useState<ThemeMode>(() => {
    const initial = readTheme();
    applyTheme(initial);
    return initial;
  });

  const [mode, setMode] = useState<AppMode>("browse");
  const [tab, setTab] = useState<SourceTab>("sessions");
  const [q, setQ] = useState("");
  const [chatQ, setChatQ] = useState("");
  const [filter, setFilter] = useState<
    "all" | "unmatched" | "assigned" | "body" | "archived" | "empty"
  >("all");
  const [archiveReason, setArchiveReason] = useState<"empty" | "irrelevant" | "other">(
    "irrelevant",
  );
  const [showArchivedProjects, setShowArchivedProjects] = useState(false);
  const [manageOpen, setManageOpen] = useState(false);
  const [manageSlug, setManageSlug] = useState("");
  const [manageAliases, setManageAliases] = useState("");
  const [manageNotes, setManageNotes] = useState("");
  const [manageConfirmDelete, setManageConfirmDelete] = useState(false);
  const [scanOpen, setScanOpen] = useState(false);
  const [scanRoot, setScanRoot] = useState("");
  const [scanWalk, setScanWalk] = useState(false);
  const [scanScope, setScanScope] = useState<"roots" | "all">("roots");
  const [scanChatsOnly, setScanChatsOnly] = useState(true);
  const [scanHideNoisy, setScanHideNoisy] = useState(true);
  const [discover, setDiscover] = useState<DiscoverReport | null>(null);

  /** When set, list shows only chats in this workspace */
  const [focusWs, setFocusWs] = useState<{
    id: string;
    path: string;
  } | null>(null);

  /** Selected product in browse (and bind product focus) */
  const [focusProduct, setFocusProduct] = useState<string | null>(null);

  const [selSessions, setSelSessions] = useState<Set<string>>(new Set());
  const [selWorkspaces, setSelWorkspaces] = useState<Set<string>>(new Set());
  const [selProducts, setSelProducts] = useState<Set<string>>(new Set());
  const [productQuery, setProductQuery] = useState("");
  const [newProductSlug, setNewProductSlug] = useState("");

  const [readingId, setReadingId] = useState<string | null>(null);
  const [detail, setDetail] = useState<SessionDetail | null>(null);
  const [readingError, setReadingError] = useState<string | null>(null);
  const [readingBusy, setReadingBusy] = useState(false);

  const load = useCallback(async () => {
    setError(null);
    try {
      const c = await api.catalog();
      setCatalog(c);
      setStatus(`Catalog ready · ${c.scraped_at ?? "no scrape stamp"}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    applyTheme(theme);
    try {
      localStorage.setItem(THEME_KEY, theme);
    } catch {
      /* ignore */
    }
  }, [theme]);

  useEffect(() => {
    if (!readingId) {
      setDetail(null);
      setReadingError(null);
      return;
    }
    let cancelled = false;
    setReadingBusy(true);
    setReadingError(null);
    void api
      .session(readingId)
      .then((d) => {
        if (!cancelled) setDetail(d);
      })
      .catch((e) => {
        if (!cancelled)
          setReadingError(e instanceof Error ? e.message : String(e));
      })
      .finally(() => {
        if (!cancelled) setReadingBusy(false);
      });
    return () => {
      cancelled = true;
    };
  }, [readingId]);

  const sessions = useMemo(() => {
    if (!catalog) return [];
    let list = catalog.sessions;
    if (focusProduct) {
      list = list.filter(
        (s) => !s.vaultArchived && s.products.includes(focusProduct),
      );
    } else if (focusWs) {
      list = list.filter((s) => s.workspaceId === focusWs.id);
    }
    if (!focusProduct) {
      if (filter === "archived") {
        list = list.filter((s) => s.vaultArchived);
      } else {
        list = list.filter((s) => !s.vaultArchived);
        if (filter === "unmatched") list = list.filter((s) => s.products.length === 0);
        if (filter === "assigned")
          list = list.filter((s) => s.assignedProducts.length > 0);
        if (filter === "body") list = list.filter((s) => s.hasTranscript);
        if (filter === "empty") list = list.filter((s) => !s.hasTranscript);
      }
    }
    const qq = q.trim().toLowerCase();
    if (qq) {
      list = list.filter(
        (s) =>
          s.name.toLowerCase().includes(qq) ||
          s.composerId.includes(qq) ||
          s.workspacePath.toLowerCase().includes(qq) ||
          s.products.some((p) => p.includes(qq)),
      );
    }
    return list;
  }, [catalog, filter, focusProduct, focusWs, q]);

  const productSummaries = useMemo(() => {
    if (!catalog) return [];
    return catalog.products
      .filter((p) => showArchivedProjects || !p.archived)
      .map((p) => {
        const bound = catalog.sessions.filter(
          (s) => !s.vaultArchived && s.products.includes(p.slug),
        );
        return { ...p, chatCount: bound.length };
      })
      .sort((a, b) => b.chatCount - a.chatCount || a.slug.localeCompare(b.slug));
  }, [catalog, showArchivedProjects]);

  const focusProductMeta = useMemo(() => {
    if (!catalog || !focusProduct) return null;
    return catalog.products.find((p) => p.slug === focusProduct) ?? null;
  }, [catalog, focusProduct]);

  const archivedProjectCount = useMemo(() => {
    if (!catalog) return 0;
    return catalog.products.filter((p) => p.archived).length;
  }, [catalog]);

  const browseChats = useMemo(() => {
    if (!catalog || !focusProduct) return [];
    let list = catalog.sessions.filter(
      (s) => !s.vaultArchived && s.products.includes(focusProduct),
    );
    const qq = chatQ.trim().toLowerCase();
    if (qq) {
      list = list.filter(
        (s) =>
          s.name.toLowerCase().includes(qq) ||
          s.composerId.includes(qq) ||
          s.workspacePath.toLowerCase().includes(qq),
      );
    }
    return list;
  }, [catalog, chatQ, focusProduct]);

  // Default to first product that has chats when browsing
  useEffect(() => {
    if (mode !== "browse" || !catalog || focusProduct) return;
    const first = productSummaries.find((p) => p.chatCount > 0);
    if (first) setFocusProduct(first.slug);
  }, [mode, catalog, focusProduct, productSummaries]);

  const filteredProducts = useMemo(() => {
    if (!catalog) return [];
    const qq = productQuery.trim().toLowerCase();
    if (!qq) return catalog.products;
    return catalog.products.filter(
      (p) =>
        p.slug.includes(qq) ||
        (p.aliases || []).some((a) => a.toLowerCase().includes(qq)),
    );
  }, [catalog, productQuery]);

  function normalizeSlug(raw: string) {
    return raw
      .trim()
      .toLowerCase()
      .replace(/\s+/g, "-")
      .replace(/[^a-z0-9-]/g, "")
      .replace(/-+/g, "-")
      .replace(/^-|-$/g, "");
  }

  function addNewProduct() {
    const slug = normalizeSlug(newProductSlug);
    if (!slug) {
      setError("Enter a project slug to add (letters, numbers, hyphens)");
      return;
    }
    const existed = Boolean(
      catalog?.products.some((p) => p.slug === slug),
    );
    void run(async () => {
      await api.createProduct(slug);
      setNewProductSlug("");
      setProductQuery("");
      setSelProducts((p) => new Set(p).add(slug));
    }, existed ? `Selected existing ${slug}` : `Added project ${slug}`);
  }

  const workspaces = useMemo(() => {
    if (!catalog) return [];
    const qq = q.trim().toLowerCase();
    if (!qq) return catalog.workspaces;
    return catalog.workspaces.filter(
      (w) =>
        w.path.toLowerCase().includes(qq) ||
        w.workspaceId.includes(qq) ||
        w.products.some((p) => p.includes(qq)),
    );
  }, [catalog, q]);

  function toggle(set: React.Dispatch<React.SetStateAction<Set<string>>>, id: string) {
    set((prev) => {
      const n = new Set(prev);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });
  }

  async function run(
    action: () => Promise<unknown>,
    ok: string,
    opts?: { clearSelection?: boolean },
  ) {
    setBusy(true);
    setError(null);
    setStatus("Working…");
    try {
      await action();
      await load();
      if (opts?.clearSelection) {
        setSelSessions(new Set());
        setSelWorkspaces(new Set());
        setSelProducts(new Set());
      }
      setStatus(ok);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setStatus("");
    } finally {
      setBusy(false);
    }
  }

  function openWorkspace(id: string, path: string) {
    setFocusWs({ id, path });
    setFocusProduct(null);
    setTab("sessions");
    setReadingId(null);
    setQ("");
  }

  function openProduct(slug: string) {
    setFocusProduct(slug);
    setFocusWs(null);
    setTab("sessions");
    setFilter("all");
    setReadingId(null);
    setQ("");
    setSelProducts(new Set([slug]));
    setManageOpen(false);
    setManageConfirmDelete(false);
  }

  function openManage(product: Product) {
    setManageSlug(product.slug);
    setManageAliases((product.aliases || []).join(", "));
    setManageNotes(product.notes || "");
    setManageConfirmDelete(false);
    setManageOpen(true);
  }

  function saveManage() {
    if (!focusProduct) return;
    const aliases = manageAliases
      .split(",")
      .map((a) => a.trim())
      .filter(Boolean);
    const nextSlug = normalizeSlug(manageSlug);
    if (!nextSlug) {
      setError("Slug must use letters, numbers, or hyphens");
      return;
    }
    void run(async () => {
      const res = await api.updateProduct(focusProduct, {
        slug: nextSlug !== focusProduct ? nextSlug : undefined,
        aliases,
        notes: manageNotes,
      });
      setFocusProduct(res.slug);
      setManageSlug(res.slug);
      setManageAliases((res.product.aliases || []).join(", "));
      setManageNotes(res.product.notes || "");
      setManageConfirmDelete(false);
    }, `Saved ${nextSlug}`);
  }

  function archiveManage(archived: boolean) {
    if (!focusProduct) return;
    void run(async () => {
      await api.updateProduct(focusProduct, { archived });
      if (archived) {
        setManageOpen(false);
        setFocusProduct(null);
      }
    }, archived ? `Archived ${focusProduct}` : `Restored ${focusProduct}`);
  }

  function deleteManage() {
    if (!focusProduct) return;
    const gone = focusProduct;
    void run(async () => {
      await api.deleteProduct(gone);
      setManageOpen(false);
      setManageConfirmDelete(false);
      setFocusProduct(null);
      setReadingId(null);
    }, `Deleted ${gone} from map (packs kept on disk)`);
  }

  function parseScanRoots() {
    return scanRoot
      .split(/[,:\n]/)
      .map((s) => s.trim())
      .filter(Boolean);
  }

  function toggleScanRoot(path: string) {
    const cur = new Set(parseScanRoots());
    if (cur.has(path)) cur.delete(path);
    else cur.add(path);
    setScanRoot(Array.from(cur).join(", "));
    setScanScope("roots");
  }

  function runDiscover() {
    const roots = parseScanRoots();
    void run(async () => {
      const report = await api.discover({
        roots: scanScope === "all" ? undefined : roots,
        walk: scanWalk && scanScope === "roots",
        all: scanScope === "all",
      });
      setDiscover(report);
      if (scanScope === "roots" && !scanRoot && report.roots.length) {
        setScanRoot(report.roots.join(", "));
      }
    }, scanScope === "all" ? "Listed all Cursor workspaces" : "Listed workspaces under roots");
  }

  function runScrape() {
    const roots = parseScanRoots();
    void run(async () => {
      const res = await api.scrape({
        roots: scanScope === "all" ? undefined : roots,
        all: scanScope === "all",
        walk: false,
        relink: true,
      });
      if (res.discover) setDiscover(res.discover);
    }, scanScope === "all" ? "Scraped all Cursor workspaces" : "Scraped workspaces under selected roots");
  }

  const scanList = useMemo(() => {
    if (!discover) return [];
    let list = discover.workspaces;
    if (scanChatsOnly) list = list.filter((w) => (w.composerCount ?? 0) > 0);
    if (scanHideNoisy) list = list.filter((w) => !w.noisy);
    return list;
  }, [discover, scanChatsOnly, scanHideNoisy]);

  function unbindSessionProduct(composerId: string, product: string) {
    void run(
      () => api.unlink({ sessions: [composerId], products: [product] }),
      `Unbound from ${product}`,
    );
  }

  const products = Array.from(selProducts);
  const sessionIds = Array.from(selSessions);
  const workspaceIds = Array.from(selWorkspaces);
  const canBind =
    products.length > 0 && (sessionIds.length > 0 || workspaceIds.length > 0);

  return (
    <div className="app">
      <aside className="rail" aria-label="Session Vault brand">
        <div className="brand">
          Session
          <span>Vault</span>
        </div>
        <div className="rail-meta">
          {mode === "browse" ? "Reading room" : "Accession desk"}
          <strong>
            {catalog
              ? mode === "browse"
                ? `${catalog.stats.products} products`
                : `${catalog.stats.unmatched} unbound`
              : "loading…"}
          </strong>
        </div>
      </aside>

      <main className="stage">
        <header className="mast mast-compact">
          <div className="mast-row">
            <div>
              <h1>{mode === "browse" ? "Reading room" : "Bind to products"}</h1>
              <p>
                {mode === "browse"
                  ? "Index → folio → transcript. Edits and context live on each reply."
                  : "Link chats and workspaces to products. Switch back to browse when you’re done."}
              </p>
            </div>
            <div className="mast-controls">
              <button
                type="button"
                className="theme-toggle"
                aria-label={
                  theme === "dark" ? "Switch to light mode" : "Switch to dark mode"
                }
                aria-pressed={theme === "dark"}
                onClick={() =>
                  setTheme((t) => (t === "dark" ? "light" : "dark"))
                }
              >
                {theme === "dark" ? "Light" : "Dark"}
              </button>
              <div className="seg mode-seg" role="tablist" aria-label="App mode">
                <button
                  type="button"
                  aria-pressed={mode === "browse"}
                  onClick={() => setMode("browse")}
                >
                  Browse
                </button>
                <button
                  type="button"
                  aria-pressed={mode === "bind"}
                  onClick={() => setMode("bind")}
                >
                  Bind
                </button>
              </div>
            </div>
          </div>
        </header>

        <div className="top-tools">
          <button type="button" className="btn-lite" disabled={busy} onClick={() => void load()}>
            Refresh
          </button>
          <button
            type="button"
            className={`btn-lite ${scanOpen ? "is-on" : ""}`}
            disabled={busy}
            onClick={() => {
              if (scanOpen) {
                setScanOpen(false);
                return;
              }
              setScanOpen(true);
              if (!discover) {
                void run(async () => {
                  const report = await api.discover({});
                  setDiscover(report);
                  if (report.roots.length) setScanRoot(report.roots.join(", "));
                }, "Located Cursor");
              }
            }}
          >
            Scan Cursor
          </button>
          {mode === "bind" && (
            <button
              type="button"
              className="btn-lite"
              disabled={busy}
              onClick={() => void run(() => api.relink(), "Product packs relinked")}
            >
              Rebuild packs
            </button>
          )}
          <span className="status-inline" role="status">
            {error ? error : status || "Ready"}
          </span>
        </div>

        {scanOpen ? (
          <div className="scan-panel" aria-label="Scan Cursor and drives">
            <div className="scan-panel-head">
              <span className="browse-pane-kicker">Scan scope</span>
              <button
                type="button"
                className="linkish"
                onClick={() => setScanOpen(false)}
              >
                Close
              </button>
            </div>
            <p className="scan-blurb">
              Same Cursor install for every folder. Pick where to scrape from —
              Developer, an external volume, or everything Cursor has opened.
            </p>

            <div className="seg scan-scope-seg" role="tablist" aria-label="Scan scope">
              <button
                type="button"
                aria-pressed={scanScope === "roots"}
                onClick={() => setScanScope("roots")}
              >
                Selected folders
              </button>
              <button
                type="button"
                aria-pressed={scanScope === "all"}
                onClick={() => setScanScope("all")}
              >
                All Cursor workspaces
              </button>
            </div>

            {scanScope === "roots" ? (
              <>
                <div className="scan-chips" aria-label="Suggested roots">
                  {(discover?.suggested_roots || []).map((chip) => {
                    const on = parseScanRoots().includes(chip.path);
                    return (
                      <button
                        key={chip.path}
                        type="button"
                        className={`scan-chip ${on ? "is-on" : ""} ${chip.kind === "volume" ? "is-volume" : ""}`}
                        title={chip.path}
                        onClick={() => toggleScanRoot(chip.path)}
                      >
                        {chip.kind === "volume" ? "Disk · " : ""}
                        {chip.label}
                      </button>
                    );
                  })}
                  {(discover?.suggested_roots || []).length === 0 ? (
                    <span className="scan-chip-empty">
                      Open Scan to load Developer / volume chips
                    </span>
                  ) : null}
                </div>
                <label className="project-manage-field">
                  <span>Custom path</span>
                  <input
                    value={scanRoot}
                    onChange={(e) => setScanRoot(e.target.value)}
                    placeholder="/Volumes/MySSD or ~/Developer"
                    spellCheck={false}
                    aria-label="Scan roots"
                  />
                </label>
                <label className="scan-check">
                  <input
                    type="checkbox"
                    checked={scanWalk}
                    onChange={(e) => setScanWalk(e.target.checked)}
                  />
                  Also walk first root for <code>.cursor</code> /{" "}
                  <code>.code-workspace</code> markers
                </label>
              </>
            ) : (
              <p className="scan-blurb scan-blurb-tight">
                Includes external drives and folders outside Developer — anything
                already opened in Cursor.
              </p>
            )}

            <div className="project-manage-actions">
              <button
                type="button"
                className="btn-lite"
                disabled={busy}
                onClick={() => runDiscover()}
              >
                Preview list
              </button>
              <button
                type="button"
                className="btn-lite"
                disabled={busy}
                onClick={() => runScrape()}
              >
                Scrape into vault
              </button>
            </div>

            {discover ? (
              <div className="scan-results">
                <div className="scan-stat">
                  Cursor:{" "}
                  <strong>
                    {discover.cursor.found ? "found" : "not found"}
                  </strong>
                  {discover.cursor.user_dir ? (
                    <span className="scan-stat-path" title={discover.cursor.user_dir}>
                      {" "}
                      · {discover.cursor.user_dir.replace(/\/Users\/[^/]+/, "~")}
                    </span>
                  ) : null}
                </div>
                <div className="scan-stat">
                  Listed: <strong>{discover.stats.workspaces}</strong>
                  {" · "}
                  with chats: <strong>{discover.stats.with_composers}</strong>
                  {discover.stats.noisy ? (
                    <>
                      {" · "}
                      noisy: <strong>{discover.stats.noisy}</strong>
                    </>
                  ) : null}
                </div>
                {discover.groups && discover.groups.length > 0 ? (
                  <div className="scan-groups">
                    {discover.groups.slice(0, 6).map((g) => (
                      <span key={g.id} className="scan-group-pill">
                        {g.label}{" "}
                        <em>
                          {g.with_composers}/{g.workspaces}
                        </em>
                      </span>
                    ))}
                  </div>
                ) : null}
                <div className="scan-checks">
                  <label className="scan-check">
                    <input
                      type="checkbox"
                      checked={scanChatsOnly}
                      onChange={(e) => setScanChatsOnly(e.target.checked)}
                    />
                    Only with chats
                  </label>
                  <label className="scan-check">
                    <input
                      type="checkbox"
                      checked={scanHideNoisy}
                      onChange={(e) => setScanHideNoisy(e.target.checked)}
                    />
                    Hide home / Applications noise
                  </label>
                </div>
                {discover.drive_scan?.ok ? (
                  <div className="scan-stat">
                    Drive markers — workspaces:{" "}
                    <strong>{discover.drive_scan.counts?.code_workspaces ?? 0}</strong>
                    {" · "}
                    .cursor dirs:{" "}
                    <strong>
                      {discover.drive_scan.counts?.cursor_project_dirs ?? 0}
                    </strong>
                  </div>
                ) : null}
                {scanList.length > 0 ? (
                  <ul className="scan-ws-list">
                    {scanList.slice(0, 16).map((w) => (
                      <li key={w.workspaceId}>
                        <span className="scan-ws-count">
                          {w.composerCount ?? 0}
                        </span>
                        <span className="scan-ws-meta">
                          <span className="scan-ws-group">
                            {w.groupLabel || "Other"}
                          </span>
                          <span
                            className="scan-ws-path"
                            title={w.path}
                          >
                            {w.short || w.path || w.workspaceId}
                          </span>
                        </span>
                      </li>
                    ))}
                    {scanList.length > 16 ? (
                      <li className="scan-ws-more">
                        +{scanList.length - 16} more
                      </li>
                    ) : null}
                  </ul>
                ) : (
                  <p className="project-manage-hint">
                    No matching workspaces. Add an external disk chip, widen the
                    path, or switch to All Cursor workspaces.
                  </p>
                )}
              </div>
            ) : null}
          </div>
        ) : null}

        {mode === "browse" ? (
          <div className={`browse ${readingId ? "browse-read" : ""}`}>
            <section className="col browse-projects" aria-label="Projects">
              <div className="browse-pane-head">
                <div className="browse-pane-kicker">Index</div>
                <div className="col-label">
                  <span>Projects</span>
                  <b>{productSummaries.length}</b>
                </div>
              </div>
              <div className="filters browse-filter">
                <input
                  type="search"
                  placeholder="Find a project…"
                  value={productQuery}
                  onChange={(e) => setProductQuery(e.target.value)}
                  aria-label="Search projects"
                />
                {archivedProjectCount > 0 ? (
                  <button
                    type="button"
                    className={`btn-lite ${showArchivedProjects ? "is-on" : ""}`}
                    onClick={() => setShowArchivedProjects((v) => !v)}
                  >
                    {showArchivedProjects
                      ? "Hide archived"
                      : `Archived (${archivedProjectCount})`}
                  </button>
                ) : null}
              </div>
              <div className="sheet browse-sheet">
                {productSummaries
                  .filter((p) => {
                    const qq = productQuery.trim().toLowerCase();
                    if (!qq) return true;
                    return (
                      p.slug.includes(qq) ||
                      (p.aliases || []).some((a) => a.toLowerCase().includes(qq))
                    );
                  })
                  .map((p, i) => (
                    <button
                      key={p.slug}
                      type="button"
                      className={`project-row ${focusProduct === p.slug ? "is-on" : ""} ${p.chatCount === 0 ? "is-empty" : ""} ${p.archived ? "is-archived" : ""}`}
                      style={{ animationDelay: `${Math.min(i, 12) * 28}ms` }}
                      onClick={() => {
                        setFocusProduct(p.slug);
                        setReadingId(null);
                        setChatQ("");
                        setManageOpen(false);
                        setManageConfirmDelete(false);
                      }}
                    >
                      <span className="project-row-idx" aria-hidden="true">
                        {String(i + 1).padStart(2, "0")}
                      </span>
                      <span className="project-row-main">
                        <span className="project-row-name">{p.slug}</span>
                        {p.archived ? (
                          <span className="project-row-alias">archived</span>
                        ) : p.aliases?.length && p.aliases[0] !== p.slug ? (
                          <span className="project-row-alias">{p.aliases[0]}</span>
                        ) : null}
                      </span>
                      <span className="project-row-count">
                        <em>{p.chatCount}</em>
                        <span>chats</span>
                      </span>
                    </button>
                  ))}
              </div>
            </section>

            <section className="col browse-chats" aria-label="Chats in project">
              <div className="browse-pane-head">
                <div className="browse-pane-kicker">Folio</div>
                {focusProduct ? (
                  <div className="browse-project-head">
                    <h2 className="browse-project-title">{focusProduct}</h2>
                    <button
                      type="button"
                      className={`btn-lite ${manageOpen ? "is-on" : ""}`}
                      onClick={() => {
                        if (manageOpen) {
                          setManageOpen(false);
                          setManageConfirmDelete(false);
                          return;
                        }
                        if (focusProductMeta) openManage(focusProductMeta);
                        else
                          openManage({
                            slug: focusProduct,
                            aliases: [focusProduct],
                            notes: "",
                          });
                      }}
                    >
                      Manage
                    </button>
                  </div>
                ) : (
                  <div className="col-label">
                    <span>Chats</span>
                  </div>
                )}
                <div className="browse-pane-meta">
                  {browseChats.length} conversation
                  {browseChats.length === 1 ? "" : "s"}
                  {readingId ? (
                    <>
                      {" · "}
                      <button
                        type="button"
                        className="linkish"
                        onClick={() => setReadingId(null)}
                      >
                        Show projects
                      </button>
                    </>
                  ) : null}
                </div>
              </div>
              {manageOpen && focusProduct ? (
                <div className="project-manage" aria-label="Manage project">
                  <div className="project-manage-head">
                    <span className="browse-pane-kicker">Manage project</span>
                    <button
                      type="button"
                      className="linkish"
                      onClick={() => {
                        setManageOpen(false);
                        setManageConfirmDelete(false);
                      }}
                    >
                      Close
                    </button>
                  </div>
                  <label className="project-manage-field">
                    <span>Slug</span>
                    <input
                      value={manageSlug}
                      onChange={(e) => setManageSlug(e.target.value)}
                      spellCheck={false}
                      aria-label="Project slug"
                    />
                  </label>
                  <label className="project-manage-field">
                    <span>Aliases</span>
                    <input
                      value={manageAliases}
                      onChange={(e) => setManageAliases(e.target.value)}
                      placeholder="comma-separated"
                      aria-label="Project aliases"
                    />
                  </label>
                  <label className="project-manage-field">
                    <span>Notes</span>
                    <textarea
                      value={manageNotes}
                      onChange={(e) => setManageNotes(e.target.value)}
                      rows={3}
                      aria-label="Project notes"
                    />
                  </label>
                  <div className="project-manage-actions">
                    <button
                      type="button"
                      className="btn-lite"
                      disabled={busy}
                      onClick={() => saveManage()}
                    >
                      Save
                    </button>
                    {focusProductMeta?.archived ? (
                      <button
                        type="button"
                        className="btn-lite"
                        disabled={busy}
                        onClick={() => archiveManage(false)}
                      >
                        Unarchive
                      </button>
                    ) : (
                      <button
                        type="button"
                        className="btn-lite"
                        disabled={busy}
                        onClick={() => archiveManage(true)}
                      >
                        Archive
                      </button>
                    )}
                    {!manageConfirmDelete ? (
                      <button
                        type="button"
                        className="btn-lite danger"
                        disabled={busy}
                        onClick={() => setManageConfirmDelete(true)}
                      >
                        Delete…
                      </button>
                    ) : (
                      <button
                        type="button"
                        className="btn-lite danger"
                        disabled={busy}
                        onClick={() => deleteManage()}
                      >
                        Confirm delete
                      </button>
                    )}
                  </div>
                  <p className="project-manage-hint">
                    Archive hides from the index. Delete removes the map entry and
                    bindings; on-disk packs under by-product/ are kept.
                  </p>
                </div>
              ) : null}
              <div className="filters browse-filter">
                <input
                  type="search"
                  placeholder="Search titles…"
                  value={chatQ}
                  onChange={(e) => setChatQ(e.target.value)}
                  aria-label="Search chats in project"
                  disabled={!focusProduct}
                />
              </div>
              <div className="sheet browse-sheet">
                {!focusProduct ? (
                  <div className="browse-empty">
                    <span className="browse-empty-mark">01</span>
                    <p>Select a project from the index.</p>
                  </div>
                ) : browseChats.length === 0 ? (
                  <div className="browse-empty">
                    <span className="browse-empty-mark">—</span>
                    <p>
                      No chats bound to <em>{focusProduct}</em> yet.
                    </p>
                    <button
                      type="button"
                      className="btn-lite"
                      onClick={() => setMode("bind")}
                    >
                      Open Bind
                    </button>
                  </div>
                ) : (
                  browseChats.map((s, i) => (
                    <button
                      key={s.composerId}
                      type="button"
                      className={`chat-row ${readingId === s.composerId ? "is-reading" : ""}`}
                      style={{ animationDelay: `${Math.min(i, 10) * 30}ms` }}
                      onClick={() => setReadingId(s.composerId)}
                    >
                      <span className="chat-row-idx" aria-hidden="true">
                        {String(i + 1).padStart(2, "0")}
                      </span>
                      <span className="chat-row-main">
                        <span className="name">{s.name}</span>
                        <span className="path">
                          {shortPath(s.workspacePath)}
                          <span className="chat-id">
                            {s.composerId.slice(0, 8)}
                          </span>
                        </span>
                      </span>
                      <span
                        className={`chat-body-mark ${s.hasTranscript ? "has-body" : ""}`}
                      >
                        {s.hasTranscript ? "body" : "meta"}
                      </span>
                    </button>
                  ))
                )}
              </div>
            </section>

            <section className="col reader-col browse-reader" aria-label="Chat reader">
              <div className="browse-pane-head browse-reader-head">
                <div className="browse-pane-kicker">Reading</div>
                <div className="col-label">
                  <span>Transcript</span>
                  {readingId ? (
                    <button
                      type="button"
                      className="btn-lite"
                      onClick={() => setReadingId(null)}
                    >
                      Close
                    </button>
                  ) : null}
                </div>
              </div>
              {readingId ? (
                <Reader
                  busy={readingBusy}
                  error={readingError}
                  detail={detail}
                  onSelectForBind={() => {
                    if (detail) {
                      setSelSessions(new Set([detail.composerId]));
                      if (focusProduct) setSelProducts(new Set([focusProduct]));
                      setMode("bind");
                      setTab("sessions");
                    }
                  }}
                  selected={detail ? selSessions.has(detail.composerId) : false}
                  onArchive={(reason) => {
                    if (!detail) return;
                    void run(
                      () => api.archive([detail.composerId], reason),
                      `Archived as ${reason}`,
                    );
                    setReadingId(null);
                  }}
                  onUnarchive={() => {
                    if (!detail) return;
                    void run(
                      () => api.unarchive([detail.composerId]),
                      "Restored from archive",
                    );
                  }}
                />
              ) : (
                <div className="reader sheet browse-reader-idle">
                  <div className="browse-idle">
                    <div className="browse-idle-brand">Session Vault</div>
                    {focusProduct ? (
                      <>
                        <h3 className="browse-idle-title">{focusProduct}</h3>
                        <p>
                          {browseChats.length
                            ? "Open a conversation from the folio to read the thread."
                            : "This project has no bound chats yet."}
                        </p>
                      </>
                    ) : (
                      <>
                        <h3 className="browse-idle-title">Reading room</h3>
                        <p>Choose a project, then a chat.</p>
                      </>
                    )}
                  </div>
                </div>
              )}
            </section>
          </div>
        ) : (
        <>
        <div className="top-tools bind-tabs">
          <div className="seg" role="tablist" aria-label="Source type">
            <button
              type="button"
              aria-pressed={tab === "sessions"}
              onClick={() => setTab("sessions")}
            >
              Chats
            </button>
            <button
              type="button"
              aria-pressed={tab === "workspaces"}
              onClick={() => {
                setTab("workspaces");
                setFocusWs(null);
                setFocusProduct(null);
              }}
            >
              Workspaces
            </button>
            <button
              type="button"
              aria-pressed={tab === "products"}
              onClick={() => {
                setTab("products");
                setFocusWs(null);
                setFocusProduct(null);
                setReadingId(null);
              }}
            >
              By product
            </button>
          </div>
        </div>

        <div className={`bench ${readingId ? "bench-read" : ""}`}>
          <section className="col" aria-label="Sources">
            <div className="col-label">
              <span>
                {tab === "workspaces"
                  ? "Workspaces"
                  : tab === "products"
                    ? "Products"
                    : focusProduct
                      ? `Chats in ${focusProduct}`
                      : focusWs
                        ? "Chats in workspace"
                        : "Conversations"}
              </span>
              <b>
                {tab === "sessions"
                  ? `${selSessions.size} selected · ${sessions.length} shown`
                  : tab === "workspaces"
                    ? `${selWorkspaces.size} selected · ${workspaces.length} shown`
                    : `${productSummaries.length} products`}
              </b>
            </div>

            {focusWs && tab === "sessions" && (
              <div className="crumb">
                <button
                  type="button"
                  className="btn-lite"
                  onClick={() => {
                    setFocusWs(null);
                    setTab("workspaces");
                  }}
                >
                  ← All workspaces
                </button>
                <span className="crumb-path">{shortPath(focusWs.path)}</span>
              </div>
            )}

            {focusProduct && tab === "sessions" && (
              <div className="crumb">
                <button
                  type="button"
                  className="btn-lite"
                  onClick={() => {
                    setFocusProduct(null);
                    setTab("products");
                  }}
                >
                  ← All products
                </button>
                <span className="crumb-path">{focusProduct}</span>
                <button
                  type="button"
                  className="btn-lite"
                  disabled={busy || sessions.length === 0}
                  onClick={() =>
                    void run(
                      () =>
                        api.unlink({
                          sessions: sessions.map((s) => s.composerId),
                          products: [focusProduct],
                        }),
                      `Unbound all shown from ${focusProduct}`,
                      { clearSelection: true },
                    )
                  }
                >
                  Unbind all shown
                </button>
              </div>
            )}

            <div className="filters">
              <input
                type="search"
                placeholder={
                  tab === "products"
                    ? "Search products…"
                    : "Search title, id, path…"
                }
                value={q}
                onChange={(e) => setQ(e.target.value)}
                aria-label="Search"
              />
              {tab === "sessions" && !focusProduct && (
                <select
                  value={filter}
                  onChange={(e) => setFilter(e.target.value as typeof filter)}
                  aria-label="Filter"
                >
                  <option value="unmatched">Unbound</option>
                  <option value="empty">Empty / no body</option>
                  <option value="all">All active</option>
                  <option value="assigned">Manual only</option>
                  <option value="body">Has transcript</option>
                  <option value="archived">Archived</option>
                </select>
              )}
            </div>

            <div className="sheet">
              {tab === "products" ? (
                productSummaries.length === 0 ? (
                  <div className="empty">No products yet.</div>
                ) : (
                  productSummaries
                    .filter((p) => {
                      const qq = q.trim().toLowerCase();
                      if (!qq) return true;
                      return (
                        p.slug.includes(qq) ||
                        (p.aliases || []).some((a) => a.toLowerCase().includes(qq))
                      );
                    })
                    .map((p) => (
                      <ProductEntry
                        key={p.slug}
                        slug={p.slug}
                        aliases={p.aliases || []}
                        chatCount={p.chatCount}
                        selected={selProducts.has(p.slug)}
                        onToggleSelect={() => toggle(setSelProducts, p.slug)}
                        onOpen={() => openProduct(p.slug)}
                      />
                    ))
                )
              ) : tab === "sessions" ? (
                sessions.length === 0 ? (
                  <div className="empty">
                    {focusProduct
                      ? `No chats linked to ${focusProduct}.`
                      : "Nothing matches these filters."}
                  </div>
                ) : (
                  sessions.map((s) => (
                    <EntryRow
                      key={s.composerId}
                      selected={selSessions.has(s.composerId)}
                      reading={readingId === s.composerId}
                      onToggleSelect={() => toggle(setSelSessions, s.composerId)}
                      onOpen={() => setReadingId(s.composerId)}
                      title={s.name}
                      path={`${shortPath(s.workspacePath)} · ${s.composerId.slice(0, 8)}`}
                      metaMarks={sessionMetaMarks(s)}
                      products={s.products}
                      highlightProduct={focusProduct}
                      busy={busy}
                      onUnbindProduct={(product) =>
                        unbindSessionProduct(s.composerId, product)
                      }
                    />
                  ))
                )
              ) : workspaces.length === 0 ? (
                <div className="empty">No workspaces found.</div>
              ) : (
                workspaces.map((w) => (
                  <WorkspaceEntry
                    key={w.workspaceId}
                    selected={selWorkspaces.has(w.workspaceId)}
                    onToggleSelect={() => toggle(setSelWorkspaces, w.workspaceId)}
                    onOpen={() => openWorkspace(w.workspaceId, w.path)}
                    title={shortPath(w.path)}
                    path={`${w.parentCount} chats · ${w.subagentCount} agents · ${w.workspaceId.slice(0, 10)}`}
                    marks={w.products.map((p) => ({ label: p, kind: "teal" as const }))}
                  />
                ))
              )}
            </div>
          </section>

          {readingId && (
            <section className="col reader-col" aria-label="Chat reader">
              <div className="col-label">
                <span>Transcript</span>
                <button
                  type="button"
                  className="btn-lite"
                  onClick={() => setReadingId(null)}
                >
                  Close
                </button>
              </div>
              <Reader
                busy={readingBusy}
                error={readingError}
                detail={detail}
                onSelectForBind={() => {
                  if (detail) toggle(setSelSessions, detail.composerId);
                }}
                selected={detail ? selSessions.has(detail.composerId) : false}
                onArchive={(reason) => {
                  if (!detail) return;
                  void run(
                    () => api.archive([detail.composerId], reason),
                    `Archived as ${reason}`,
                  );
                  setReadingId(null);
                }}
                onUnarchive={() => {
                  if (!detail) return;
                  void run(
                    () => api.unarchive([detail.composerId]),
                    "Restored from archive",
                  );
                }}
              />
            </section>
          )}

          <section className="col" aria-label="Products">
            <div className="col-label">
              <span>Products</span>
              <b>{selProducts.size} selected</b>
            </div>
            <div className="product-tools">
              <input
                type="search"
                placeholder="Search products…"
                value={productQuery}
                onChange={(e) => setProductQuery(e.target.value)}
                aria-label="Search products"
              />
            </div>
            <div className="product-add">
              <input
                type="text"
                placeholder="new-project-slug"
                value={newProductSlug}
                onChange={(e) => setNewProductSlug(e.target.value)}
                aria-label="New project slug"
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    addNewProduct();
                  }
                }}
              />
              <button
                type="button"
                className="btn-lite"
                disabled={busy || !normalizeSlug(newProductSlug)}
                onClick={() => addNewProduct()}
              >
                Add project
              </button>
            </div>
            <div className="sheet">
              {filteredProducts.length === 0 ? (
                <div className="empty">
                  {productQuery.trim()
                    ? "No products match this search."
                    : "No products yet. Add a project above."}
                </div>
              ) : (
                filteredProducts.map((p) => (
                  <div
                    key={p.slug}
                    className={`product ${selProducts.has(p.slug) ? "is-on" : ""}`}
                  >
                    <label className="product-check">
                      <input
                        type="checkbox"
                        checked={selProducts.has(p.slug)}
                        onChange={() => toggle(setSelProducts, p.slug)}
                      />
                      <span>
                        <div className="slug">{p.slug}</div>
                        <div className="aliases">
                          {(p.aliases || []).join(" · ")}
                        </div>
                      </span>
                    </label>
                    <button
                      type="button"
                      className="btn-lite product-view"
                      onClick={() => openProduct(p.slug)}
                    >
                      View
                    </button>
                  </div>
                ))
              )}
            </div>
          </section>

          <aside className="bind" aria-label="Bind actions">
            <h2>Bind</h2>
            <p className="blurb">
              Bind adds products. Click a product tag on a chat to unbind that one,
              or open By product → View to clean a whole product.
            </p>
            <div className="recipe" aria-live="polite">
              <div>
                chats <strong>{sessionIds.length || "—"}</strong>
              </div>
              <div>
                workspaces <strong>{workspaceIds.length || "—"}</strong>
              </div>
              <div>
                products <strong>{products.length ? products.join(", ") : "—"}</strong>
              </div>
            </div>

            <div className="actions">
              <button
                type="button"
                className="btn btn-bind"
                disabled={busy || !canBind}
                onClick={() =>
                  void run(
                    () =>
                      api.link({
                        sessions: sessionIds,
                        workspaces: workspaceIds,
                        products,
                      }),
                    `Bound → ${products.join(", ")}`,
                    { clearSelection: true },
                  )
                }
              >
                Bind
              </button>
              <button
                type="button"
                className="btn"
                disabled={busy || sessionIds.length === 0}
                onClick={() =>
                  void run(
                    () => api.setSession(sessionIds, products),
                    products.length ? "Chat assignments replaced" : "Chat assignments cleared",
                  )
                }
              >
                Replace on chats
              </button>
              <button
                type="button"
                className="btn"
                disabled={busy || workspaceIds.length === 0}
                onClick={() =>
                  void run(
                    () => api.setWorkspace(workspaceIds, products),
                    products.length
                      ? "Workspace assignments replaced"
                      : "Workspace assignments cleared",
                  )
                }
              >
                Replace on workspaces
              </button>
              <button
                type="button"
                className="btn btn-danger"
                disabled={busy || (sessionIds.length === 0 && workspaceIds.length === 0)}
                onClick={() =>
                  void run(
                    () =>
                      api.unlink({
                        sessions: sessionIds,
                        workspaces: workspaceIds,
                        products: products.length ? products : undefined,
                      }),
                    "Unbound",
                  )
                }
              >
                Unbind
              </button>
              <button
                type="button"
                className="btn btn-danger"
                disabled={busy || sessionIds.length === 0}
                onClick={() =>
                  void run(
                    () => api.archive(sessionIds, archiveReason),
                    `Archived ${sessionIds.length} as ${archiveReason}`,
                  )
                }
              >
                Archive selected
              </button>
              <label className="archive-reason">
                <span>Reason</span>
                <select
                  value={archiveReason}
                  onChange={(e) =>
                    setArchiveReason(e.target.value as typeof archiveReason)
                  }
                >
                  <option value="empty">Empty</option>
                  <option value="irrelevant">Irrelevant</option>
                  <option value="other">Other</option>
                </select>
              </label>
              <button
                type="button"
                className="btn"
                disabled={busy || sessionIds.length === 0}
                onClick={() =>
                  void run(() => api.unarchive(sessionIds), "Restored from archive")
                }
              >
                Unarchive selected
              </button>
              <button
                type="button"
                className="btn btn-ghost"
                disabled={busy || !catalog}
                onClick={() => {
                  if (!catalog) return;
                  const emptyIds = catalog.sessions
                    .filter((s) => !s.vaultArchived && !s.hasTranscript)
                    .map((s) => s.composerId);
                  if (!emptyIds.length) {
                    setStatus("No empty active chats to archive");
                    return;
                  }
                  void run(
                    () => api.archive(emptyIds, "empty"),
                    `Archived ${emptyIds.length} empty chats`,
                  );
                }}
              >
                Archive all empty
              </button>
              <button
                type="button"
                className="btn btn-ghost"
                disabled={busy}
                onClick={() => {
                  setSelSessions(new Set());
                  setSelWorkspaces(new Set());
                  setSelProducts(new Set());
                }}
              >
                Clear selection
              </button>
            </div>

            <div className={`status-line ${error ? "err" : "ok"}`} role="status">
              {error ? error : status || "Ready"}
            </div>
          </aside>
        </div>
        </>
        )}
      </main>
    </div>
  );
}

function shortPath(p: string) {
  if (!p) return "(unknown)";
  const parts = p.replace(/\/$/, "").split("/");
  return parts.slice(-2).join("/") || p;
}

function sessionMetaMarks(s: Session) {
  const marks: { label: string; kind: "teal" | "warn" | "mute" }[] = [];
  if (s.vaultArchived) {
    marks.push({
      label: `archived:${s.archiveMeta?.reason || "yes"}`,
      kind: "warn",
    });
  }
  marks.push({
    label: s.hasTranscript ? "body" : "meta only",
    kind: s.hasTranscript ? "teal" : "warn",
  });
  marks.push({ label: s.linkSource, kind: s.linkSource === "auto" ? "mute" : "teal" });
  return marks;
}

function EntryRow({
  selected,
  reading,
  onToggleSelect,
  onOpen,
  title,
  path,
  metaMarks,
  products,
  highlightProduct,
  busy,
  onUnbindProduct,
}: {
  selected: boolean;
  reading: boolean;
  onToggleSelect: () => void;
  onOpen: () => void;
  title: string;
  path: string;
  metaMarks: { label: string; kind: "teal" | "warn" | "mute" }[];
  products: string[];
  highlightProduct?: string | null;
  busy?: boolean;
  onUnbindProduct: (product: string) => void;
}) {
  return (
    <div className={`entry ${selected ? "is-on" : ""} ${reading ? "is-reading" : ""}`}>
      <input
        type="checkbox"
        checked={selected}
        onChange={onToggleSelect}
        onClick={(e) => e.stopPropagation()}
        aria-label={`Select ${title}`}
      />
      <div className="entry-body">
        <button type="button" className="entry-open" onClick={onOpen}>
          <div className="name">{title}</div>
          <div className="path">{path}</div>
          {metaMarks.length > 0 && (
            <div className="marks">
              {metaMarks.map((m, i) => (
                <span key={`${m.label}-${i}`} className={`mark ${m.kind}`}>
                  {m.label}
                </span>
              ))}
            </div>
          )}
          <span className="open-hint">Read →</span>
        </button>
        {products.length > 0 && (
          <div className="marks product-marks" aria-label="Bound products">
            {products.map((p) => (
              <button
                key={p}
                type="button"
                className={`mark-unbind ${highlightProduct === p ? "is-focus" : ""}`}
                disabled={busy}
                title={`Unbind from ${p}`}
                onClick={(e) => {
                  e.stopPropagation();
                  onUnbindProduct(p);
                }}
              >
                {p}
                <span aria-hidden="true"> ×</span>
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function ProductEntry({
  slug,
  aliases,
  chatCount,
  selected,
  onToggleSelect,
  onOpen,
}: {
  slug: string;
  aliases: string[];
  chatCount: number;
  selected: boolean;
  onToggleSelect: () => void;
  onOpen: () => void;
}) {
  return (
    <div className={`entry ${selected ? "is-on" : ""}`}>
      <input
        type="checkbox"
        checked={selected}
        onChange={onToggleSelect}
        onClick={(e) => e.stopPropagation()}
        aria-label={`Select product ${slug}`}
      />
      <button type="button" className="entry-open" onClick={onOpen}>
        <div className="name">{slug}</div>
        <div className="path">
          {chatCount} chat{chatCount === 1 ? "" : "s"}
          {aliases.length ? ` · ${aliases.join(" · ")}` : ""}
        </div>
        <span className="open-hint">Connected chats →</span>
      </button>
    </div>
  );
}

function WorkspaceEntry({
  selected,
  onToggleSelect,
  onOpen,
  title,
  path,
  marks,
}: {
  selected: boolean;
  onToggleSelect: () => void;
  onOpen: () => void;
  title: string;
  path: string;
  marks: { label: string; kind: "teal" | "warn" | "mute" }[];
}) {
  return (
    <div className={`entry ${selected ? "is-on" : ""}`}>
      <input
        type="checkbox"
        checked={selected}
        onChange={onToggleSelect}
        onClick={(e) => e.stopPropagation()}
        aria-label={`Select workspace ${title}`}
      />
      <button type="button" className="entry-open" onClick={onOpen}>
        <div className="name">{title}</div>
        <div className="path">{path}</div>
        {marks.length > 0 && (
          <div className="marks">
            {marks.map((m, i) => (
              <span key={`${m.label}-${i}`} className={`mark ${m.kind}`}>
                {m.label}
              </span>
            ))}
          </div>
        )}
        <span className="open-hint">Open chats →</span>
      </button>
    </div>
  );
}

function Reader({
  busy,
  error,
  detail,
  onSelectForBind,
  selected,
  onArchive,
  onUnarchive,
}: {
  busy: boolean;
  error: string | null;
  detail: SessionDetail | null;
  onSelectForBind: () => void;
  selected: boolean;
  onArchive: (reason: "empty" | "irrelevant" | "other") => void;
  onUnarchive: () => void;
}) {
  const [openPanel, setOpenPanel] = useState<{
    exchangeId: number;
    kind: "changes" | "refs";
  } | null>(null);

  useEffect(() => {
    setOpenPanel(null);
  }, [detail?.composerId]);

  if (busy) return <div className="reader sheet"><div className="empty">Loading transcript…</div></div>;
  if (error) return <div className="reader sheet"><div className="empty">{error}</div></div>;
  if (!detail) return <div className="reader sheet"><div className="empty">Select a chat to read.</div></div>;

  const emptyLooking = !detail.hasTranscript;
  const exchanges = detail.exchanges || [];
  const useExchanges = exchanges.length > 0;

  return (
    <div className="reader sheet">
      <header className="reader-head">
        <div className="reader-head-main">
          <h3>{detail.name}</h3>
          <p className="path">
            {detail.composerId.slice(0, 8)}
            {detail.bodySource ? ` · ${detail.bodySource}` : ""}
            {useExchanges ? ` · ${exchanges.length} turns` : ""}
            {detail.truncated ? " · truncated" : ""}
            {!detail.hasTranscript ? " · no messages" : ""}
            {detail.vaultArchived
              ? ` · archived (${detail.archiveMeta?.reason || "yes"})`
              : ""}
          </p>
        </div>
        <div className="reader-actions">
          <button type="button" className="btn-lite" onClick={onSelectForBind}>
            {selected ? "Selected for bind" : "Select for bind"}
          </button>
          {detail.vaultArchived ? (
            <button type="button" className="btn-lite" onClick={onUnarchive}>
              Unarchive
            </button>
          ) : (
            <button
              type="button"
              className="btn-lite"
              onClick={() => onArchive(emptyLooking ? "empty" : "irrelevant")}
            >
              Archive {emptyLooking ? "empty" : "irrelevant"}
            </button>
          )}
        </div>
      </header>

      <div className="reader-body">
        <div className="reader-thread">
          {useExchanges
            ? exchanges.map((ex) => (
                <ExchangeBlock
                  key={ex.id}
                  exchange={ex}
                  openPanel={
                    openPanel?.exchangeId === ex.id ? openPanel.kind : null
                  }
                  onToggle={(kind) =>
                    setOpenPanel((cur) =>
                      cur?.exchangeId === ex.id && cur.kind === kind
                        ? null
                        : { exchangeId: ex.id, kind },
                    )
                  }
                  onClosePanel={() => setOpenPanel(null)}
                />
              ))
            : detail.turns.map((t, i) => (
                <article key={i} className={`bubble bubble-${t.role}`}>
                  <div className="bubble-label">
                    {t.role === "user" ? "You" : t.role === "assistant" ? "Cursor" : t.role}
                  </div>
                  <ChatProse text={t.text} dense={t.role === "user"} />
                </article>
              ))}
        </div>
      </div>
    </div>
  );
}

function ExchangeBlock({
  exchange,
  openPanel,
  onToggle,
  onClosePanel,
}: {
  exchange: Exchange;
  openPanel: "changes" | "refs" | null;
  onToggle: (kind: "changes" | "refs") => void;
  onClosePanel: () => void;
}) {
  const changeCount = exchange.changeCount || 0;
  const editCount = exchange.editCount ?? exchange.edits?.length ?? 0;
  const refCount = exchange.refCount || 0;
  const n = String(exchange.id + 1).padStart(2, "0");

  return (
    <section className="exchange" aria-label={`Turn ${exchange.id + 1}`}>
      <div className="exchange-idx" aria-hidden="true">
        {n}
      </div>
      <div className="exchange-stack">
        {exchange.userText ? (
          <article className="bubble bubble-user">
            <div className="bubble-label">You</div>
            <ChatProse text={exchange.userText} dense />
          </article>
        ) : null}

        {(editCount > 0 || changeCount > 0 || refCount > 0) && (
          <div className="exchange-tools">
            <button
              type="button"
              className={`btn-lite ${openPanel === "changes" ? "is-on" : ""}`}
              disabled={changeCount === 0 && editCount === 0}
              onClick={() => onToggle("changes")}
              title="Files Cursor edited for this reply (with diffs)"
            >
              Edits
              {editCount
                ? ` · ${editCount}`
                : changeCount
                  ? ` · ${changeCount}`
                  : ""}
            </button>
            <button
              type="button"
              className={`btn-lite ${openPanel === "refs" ? "is-on" : ""}`}
              disabled={refCount === 0}
              onClick={() => onToggle("refs")}
              title="What you shared + context Cursor used for this reply"
            >
              Context
              {refCount
                ? ` · ${refCount}${
                    exchange.sharedCount
                      ? ` (${exchange.sharedCount} shared)`
                      : ""
                  }`
                : ""}
            </button>
          </div>
        )}

        {openPanel === "changes" && (
          <ArtifactPanel
            title="Edits for this reply"
            subtitle="Code Cursor changed after your message"
            sections={[]}
            edits={exchange.edits?.length ? exchange.edits : undefined}
            fallbackFiles={
              !exchange.edits?.length ? exchange.changes || [] : undefined
            }
            onClose={onClosePanel}
          />
        )}

        {openPanel === "refs" && (
          <ArtifactPanel
            title="Context for this reply"
            subtitle="Your shares and what Cursor read"
            sections={[
              ...(exchange.shared?.length
                ? [
                    {
                      label: "Shared by you",
                      items: exchange.shared,
                    },
                  ]
                : []),
              {
                label: "Context Cursor used",
                items: exchange.context || [],
                empty: "No reads or @mentions for this reply.",
              },
            ]}
            onClose={onClosePanel}
          />
        )}

        {exchange.assistantText ? (
          <article className="bubble bubble-assistant">
            <div className="bubble-label">Cursor</div>
            <ChatProse text={exchange.assistantText} />
          </article>
        ) : null}
      </div>
    </section>
  );
}

function ArtifactPanel({
  title,
  subtitle,
  sections,
  edits,
  fallbackFiles,
  onClose,
}: {
  title: string;
  subtitle?: string;
  sections: {
    label: string;
    items: ArtifactItem[];
    empty?: string;
  }[];
  edits?: EditEvent[];
  fallbackFiles?: ArtifactItem[];
  onClose: () => void;
}) {
  return (
    <div className="artifact-panel" role="region" aria-label={title}>
      <div className="artifact-panel-head">
        <div>
          <strong>{title}</strong>
          {subtitle ? <div className="artifact-sub">{subtitle}</div> : null}
        </div>
        <button type="button" className="btn-lite" onClick={onClose}>
          Close
        </button>
      </div>

      {edits && edits.length > 0 ? (
        <div className="artifact-section">
          <div className="artifact-section-label">
            Diffs · {edits.length}
          </div>
          <ul className="edit-list">
            {edits.map((ed, i) => (
              <li key={`${ed.path}-${i}`} className="edit-item">
                <div className="edit-item-head">
                  <code className="artifact-path" title={ed.path}>
                    {ed.short || ed.path}
                  </code>
                  <span className="artifact-meta">
                    {ed.action}
                    {ed.linesAdded != null
                      ? ` · +${ed.linesAdded}/−${ed.linesRemoved ?? 0}`
                      : ""}
                  </span>
                </div>
                {ed.diff ? (
                  <DiffBlock text={ed.diff} />
                ) : ed.preview ? (
                  <pre className="edit-diff edit-preview">{ed.preview}</pre>
                ) : (
                  <div className="artifact-empty">No diff payload stored.</div>
                )}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {fallbackFiles && fallbackFiles.length > 0 ? (
        <div className="artifact-section">
          <div className="artifact-section-label">Edited files</div>
          <ul className="artifact-list">
            {fallbackFiles.map((it) => (
              <li key={it.path}>
                <code className="artifact-path" title={it.path}>
                  {it.short || it.path}
                </code>
                <span className="artifact-meta">
                  {(it.actions || []).join(" · ")}
                  {it.count > 1 ? ` · ×${it.count}` : ""}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {sections.map((sec) => (
        <div key={sec.label} className="artifact-section">
          <div className="artifact-section-label">{sec.label}</div>
          {sec.items.length === 0 ? (
            <div className="empty artifact-empty">{sec.empty || "None"}</div>
          ) : (
            <ul className="artifact-list">
              {sec.items.map((it) => (
                <li key={`${sec.label}:${it.path}`}>
                  <code className="artifact-path" title={it.path}>
                    {it.short || it.path}
                  </code>
                  <span className="artifact-meta">
                    {(it.actions || it.kinds || []).join(" · ")}
                    {it.created ? " · created" : ""}
                    {it.count > 1 ? ` · ×${it.count}` : ""}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      ))}

      {!edits?.length && !fallbackFiles?.length && sections.every((s) => !s.items.length) ? (
        <div className="empty artifact-empty">No file edits in this reply.</div>
      ) : null}
    </div>
  );
}

function diffLineClass(line: string): string {
  if (line.startsWith("+++") || line.startsWith("---")) return "diff-meta";
  if (line.startsWith("@@")) return "diff-hunk";
  if (line.startsWith("+")) return "diff-add";
  if (line.startsWith("-")) return "diff-del";
  return "diff-ctx";
}

function DiffBlock({ text }: { text: string }) {
  const lines = text.replace(/\n$/, "").split("\n");
  return (
    <pre className="edit-diff" role="text">
      {lines.map((line, i) => (
        <span key={i} className={`diff-line ${diffLineClass(line)}`}>
          {line || " "}
          {"\n"}
        </span>
      ))}
    </pre>
  );
}
