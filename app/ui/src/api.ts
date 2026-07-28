export type Product = {
  slug: string;
  aliases: string[];
  notes: string;
  archived?: boolean;
  archived_at?: string | null;
};

export type Session = {
  composerId: string;
  name: string;
  workspaceId: string;
  workspacePath: string;
  hasTranscript: boolean;
  isArchived: boolean;
  vaultArchived?: boolean;
  archiveMeta?: { reason?: string; note?: string; archived_at?: string } | null;
  products: string[];
  linkSource: string;
  assignedProducts: string[];
};

export type Workspace = {
  workspaceId: string;
  path: string;
  type?: string;
  parentCount: number;
  subagentCount: number;
  products: string[];
};

export type Catalog = {
  scraped_at: string | null;
  sessions: Session[];
  workspaces: Workspace[];
  products: Product[];
  stats: {
    sessions: number;
    workspaces: number;
    products: number;
    unmatched: number;
    with_body: number;
    archived?: number;
    active?: number;
  };
  assignments: {
    session_products: Record<string, string[]>;
    workspace_products: Record<string, string[]>;
  };
};

export type DiscoverReport = {
  cursor: {
    found: boolean;
    user_dir: string | null;
    global_db: string | null;
    global_db_exists: boolean;
    workspace_storage: string | null;
    projects: string | null;
    candidates: string[];
  };
  scope?: "all" | "roots";
  roots: string[];
  suggested_roots?: Array<{ path: string; label: string; kind: string }>;
  volumes?: Array<{ path: string; label: string; kind: string }>;
  workspaces: Array<{
    workspaceId: string;
    path: string;
    type?: string;
    exists?: boolean;
    composerCount?: number;
    group?: string;
    groupLabel?: string;
    noisy?: boolean;
    short?: string;
  }>;
  stats: {
    workspaces: number;
    with_composers: number;
    useful?: number;
    noisy?: number;
    path_missing: number;
  };
  groups?: Array<{
    id: string;
    label: string;
    workspaces: number;
    with_composers: number;
  }>;
  drive_scan?: {
    root: string;
    ok: boolean;
    error?: string;
    counts?: { code_workspaces: number; cursor_project_dirs: number };
    code_workspaces?: Array<{ path: string }>;
    cursor_project_dirs?: Array<{ path: string }>;
  } | null;
};

export type ScrapeReport = {
  scraped_at: string;
  roots: string[];
  totals: {
    workspaces: number;
    composers: number;
    with_transcript: number;
    without_transcript: number;
    skipped_outside_roots?: number;
  };
};

export type ArtifactItem = {
  path: string;
  short: string;
  count: number;
  actions?: string[];
  kinds?: string[];
  created?: boolean;
  status?: string;
};

export type EditEvent = {
  path: string;
  short: string;
  action: string;
  status?: string;
  diff?: string | null;
  preview?: string | null;
  linesAdded?: number | null;
  linesRemoved?: number | null;
};

export type Exchange = {
  id: number;
  userText: string;
  assistantText: string;
  changes: ArtifactItem[];
  edits?: EditEvent[];
  editCount?: number;
  context: ArtifactItem[];
  shared: ArtifactItem[];
  changeCount: number;
  contextCount: number;
  sharedCount: number;
  refCount: number;
};

export type Turn = {
  role: string;
  text: string;
  exchangeId?: number;
};

export type SessionDetail = {
  composerId: string;
  workspaceId: string | null;
  name: string;
  hasTranscript: boolean;
  truncated: boolean;
  markdown: string;
  turns: Turn[];
  exchanges?: Exchange[];
  bodySource?: string;
  vaultArchived?: boolean;
  archiveMeta?: { reason?: string; note?: string; archived_at?: string } | null;
  changes?: ArtifactItem[];
  refs?: ArtifactItem[];
  context?: ArtifactItem[];
  shared?: ArtifactItem[];
  changeCount?: number;
  refCount?: number;
  contextCount?: number;
  sharedCount?: number;
  artifactsSource?: string;
  artifactStats?: {
    toolEdits?: number;
    toolReads?: number;
    linesAdded?: number;
    linesRemoved?: number;
    filesChangedCount?: number;
    exchangeCount?: number;
  };
};

export type WorkspaceDetail = {
  workspaceId: string;
  path: string;
  type?: string;
  products: string[];
  sessions: Session[];
};

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    const t = await res.text();
    throw new Error(t || res.statusText);
  }
  return res.json() as Promise<T>;
}

export const api = {
  catalog: () => req<Catalog>("/api/catalog"),
  session: (composerId: string) =>
    req<SessionDetail>(`/api/session/${encodeURIComponent(composerId)}`),
  workspace: (workspaceId: string) =>
    req<WorkspaceDetail>(`/api/workspace/${encodeURIComponent(workspaceId)}`),
  createProduct: (slug: string, notes = "") =>
    req<{ ok: boolean; slug: string }>("/api/products", {
      method: "POST",
      body: JSON.stringify({ slug, notes }),
    }),
  updateProduct: (
    slug: string,
    body: {
      slug?: string;
      aliases?: string[];
      notes?: string;
      archived?: boolean;
      relink?: boolean;
    },
  ) =>
    req<{
      ok: boolean;
      slug: string;
      product: Product & { archived?: boolean };
    }>(`/api/products/${encodeURIComponent(slug)}`, {
      method: "PATCH",
      body: JSON.stringify({ relink: true, ...body }),
    }),
  deleteProduct: (slug: string) =>
    req<{ ok: boolean }>(`/api/products/${encodeURIComponent(slug)}`, {
      method: "DELETE",
    }),
  discover: (opts?: { roots?: string[]; walk?: boolean; all?: boolean }) => {
    const params = new URLSearchParams();
    for (const r of opts?.roots || []) params.append("root", r);
    if (opts?.walk) params.set("walk", "1");
    if (opts?.all) params.set("all", "1");
    const q = params.toString();
    return req<DiscoverReport>(`/api/discover${q ? `?${q}` : ""}`);
  },
  scrape: (body?: {
    roots?: string[];
    all?: boolean;
    walk?: boolean;
    discover_only?: boolean;
    relink?: boolean;
  }) =>
    req<{
      ok: boolean;
      report?: ScrapeReport;
      discover?: DiscoverReport;
      error?: string;
    }>("/api/scrape", {
      method: "POST",
      body: JSON.stringify(body || {}),
    }),
  link: (body: {
    sessions?: string[];
    workspaces?: string[];
    products: string[];
  }) =>
    req("/api/assignments", {
      method: "PUT",
      body: JSON.stringify({ mode: "link", relink: true, ...body }),
    }),
  unlink: (body: {
    sessions?: string[];
    workspaces?: string[];
    products?: string[];
  }) =>
    req("/api/assignments", {
      method: "PUT",
      body: JSON.stringify({ mode: "unlink", relink: true, ...body }),
    }),
  setSession: (sessions: string[], products: string[]) =>
    req("/api/assignments", {
      method: "PUT",
      body: JSON.stringify({
        mode: "set_session",
        sessions,
        products,
        relink: true,
      }),
    }),
  setWorkspace: (workspaces: string[], products: string[]) =>
    req("/api/assignments", {
      method: "PUT",
      body: JSON.stringify({
        mode: "set_workspace",
        workspaces,
        products,
        relink: true,
      }),
    }),
  archive: (
    sessions: string[],
    reason: "empty" | "irrelevant" | "other" = "irrelevant",
    note = "",
  ) =>
    req("/api/assignments", {
      method: "PUT",
      body: JSON.stringify({
        mode: "archive",
        sessions,
        reason,
        note,
        relink: true,
      }),
    }),
  unarchive: (sessions: string[]) =>
    req("/api/assignments", {
      method: "PUT",
      body: JSON.stringify({
        mode: "unarchive",
        sessions,
        relink: true,
      }),
    }),
  relink: () => req("/api/relink", { method: "POST", body: "{}" }),
};
