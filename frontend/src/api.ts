import type { Category, Filters, Product, SearchResponse, WebSearchResponse } from "./types";

async function parse<T>(r: Response): Promise<T> {
  if (!r.ok) {
    let msg = `Lỗi ${r.status}`;
    try {
      const j = await r.json();
      if (typeof j.detail === "string") msg = j.detail;
      else if (Array.isArray(j.detail)) msg = j.detail.map((d: { msg: string }) => d.msg).join("; ");
    } catch {
      /* giữ thông báo mặc định */
    }
    throw new Error(msg);
  }
  return r.json() as Promise<T>;
}

export const getCategories = () => fetch("/api/categories").then((r) => parse<Category[]>(r));
export const getFilters = () => fetch("/api/filters").then((r) => parse<Filters>(r));
export const getSamples = () => fetch("/api/samples?n=6").then((r) => parse<Product[]>(r));
export const getProduct = (id: number) => fetch(`/api/products/${id}`).then((r) => parse<Product>(r));
export const getSimilar = (id: number, topK = 12) =>
  fetch(`/api/products/${id}/similar?top_k=${topK}`).then((r) =>
    parse<{ product: Product; results: Product[] }>(r)
  );

export const getHealth = () =>
  fetch("/api/health").then((r) =>
    parse<{ remove_bg_available: boolean; remove_bg_default: boolean; web_search_available: boolean }>(r)
  );

export function searchImage(file: Blob, category: string, topK: number, removeBg: boolean): Promise<SearchResponse> {
  const fd = new FormData();
  fd.append("file", file, (file as File).name || "query.png");
  fd.append("category", category);
  fd.append("top_k", String(topK));
  fd.append("remove_bg", removeBg ? "true" : "false");
  return fetch("/api/search", { method: "POST", body: fd }).then((r) => parse<SearchResponse>(r));
}

export function searchWeb(file: Blob, query: string, topK: number, removeBg: boolean): Promise<WebSearchResponse> {
  const fd = new FormData();
  fd.append("file", file, (file as File).name || "query.png");
  fd.append("query", query);
  fd.append("top_k", String(Math.min(topK, 32)));
  fd.append("remove_bg", removeBg ? "true" : "false");
  return fetch("/api/search_web", { method: "POST", body: fd }).then((r) => parse<WebSearchResponse>(r));
}
