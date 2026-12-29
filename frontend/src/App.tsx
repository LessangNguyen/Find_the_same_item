import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { getCategories, getHealth, getSamples, searchImage, searchWeb } from "./api";
import Cropper from "./components/Cropper";
import ProductCard from "./components/ProductCard";
import ProductModal from "./components/ProductModal";
import Uploader from "./components/Uploader";
import type { Category, Product, SearchResponse, WebSearchResponse } from "./types";

const MAX_BYTES = 10 * 1024 * 1024;
const TYPES = ["image/jpeg", "image/png", "image/webp"];

export default function App() {
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState("");
  const getCrop = useRef<(() => Promise<Blob | null>) | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [samples, setSamples] = useState<Product[]>([]);
  const [category, setCategory] = useState("auto");
  const [topK, setTopK] = useState(20);
  const [removeBg, setRemoveBg] = useState(false);
  const [bgAvailable, setBgAvailable] = useState(true);
  const [mode, setMode] = useState<"local" | "web">("local");
  const [webAvailable, setWebAvailable] = useState(false);
  const [webQuery, setWebQuery] = useState("");
  const [webResp, setWebResp] = useState<WebSearchResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [resp, setResp] = useState<SearchResponse | null>(null);
  const [colour, setColour] = useState("");
  const [gender, setGender] = useState("");
  const [open, setOpen] = useState<Product | null>(null);

  useEffect(() => {
    getCategories().then(setCategories).catch((e: Error) => setError(e.message));
    getSamples().then(setSamples).catch(() => undefined);
    getHealth()
      .then((h) => {
        setRemoveBg(h.remove_bg_default);
        setBgAvailable(h.remove_bg_available);
        setWebAvailable(h.web_search_available);
      })
      .catch(() => undefined);
  }, []);

  const pick = useCallback((f: File) => {
    setError("");
    if (!TYPES.includes(f.type)) return setError("Chỉ nhận ảnh JPG, PNG hoặc WEBP.");
    if (f.size > MAX_BYTES) return setError("Ảnh vượt quá 10 MB.");
    setFile(f);
    setResp(null);
    setWebResp(null);
    setColour("");
    setGender("");
  }, []);

  useEffect(() => {
    if (!file) return setPreviewUrl("");
    const u = URL.createObjectURL(file);
    setPreviewUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [file]);

  useEffect(() => {
    const h = (e: ClipboardEvent) => {
      const item = Array.from(e.clipboardData?.items ?? []).find((i) => i.type.startsWith("image/"));
      const f = item?.getAsFile();
      if (f) pick(f);
    };
    window.addEventListener("paste", h);
    return () => window.removeEventListener("paste", h);
  }, [pick]);

  const run = async () => {
    if (!file) return;
    setLoading(true);
    setError("");
    try {
      const cropped = getCrop.current ? await getCrop.current() : null;
      const blob = cropped ?? file;
      if (mode === "web") {
        const wr = await searchWeb(blob, webQuery, topK, removeBg);
        setWebResp(wr);
        setResp(null);
      } else {
        const r = await searchImage(blob, category, topK, removeBg);
        setResp(r);
        setWebResp(null);
        setColour("");
        setGender("");
      }
    } catch (e) {
      setResp(null);
      setWebResp(null);
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  const shown = useMemo(
    () => (resp?.results ?? []).filter((p) => (!colour || p.colour === colour) && (!gender || p.gender === gender)),
    [resp, colour, gender]
  );
  const resColours = useMemo(() => [...new Set((resp?.results ?? []).map((p) => p.colour).filter(Boolean))] as string[], [resp]);
  const resGenders = useMemo(() => [...new Set((resp?.results ?? []).map((p) => p.gender).filter(Boolean))] as string[], [resp]);

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-10 bg-brand-600 text-white shadow">
        <div className="mx-auto flex max-w-6xl items-center gap-3 px-4 py-3">
          <span className="text-2xl">🛍️</span>
          <h1 className="text-lg font-bold sm:text-xl">Tìm sản phẩm bằng hình ảnh</h1>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-6">
        <section className="grid gap-6 rounded-2xl bg-white p-4 shadow-sm md:grid-cols-2 md:p-6">
          <div>
            <h2 className="mb-3 font-semibold">1. Chọn ảnh sản phẩm</h2>
            {file && previewUrl ? (
              <div>
                <Cropper src={previewUrl} onChange={(g) => (getCrop.current = g)} />
                <button className="mt-3 text-sm text-gray-600 underline" onClick={() => setFile(null)}>
                  Chọn ảnh khác
                </button>
              </div>
            ) : (
              <Uploader samples={samples} onFile={pick} />
            )}
          </div>
          <div>
            <h2 className="mb-3 font-semibold">2. Tuỳ chọn tìm kiếm</h2>
            <div className="mb-4 grid grid-cols-2 gap-2 rounded-lg bg-gray-100 p-1 text-sm">
              <button
                type="button"
                data-testid="mode-local"
                onClick={() => setMode("local")}
                className={`rounded-md py-2 font-medium transition ${
                  mode === "local" ? "bg-white text-brand-700 shadow-sm" : "text-gray-600 hover:text-gray-900"
                }`}
              >
                Trong kho (nhanh)
              </button>
              <button
                type="button"
                data-testid="mode-web"
                disabled={!webAvailable}
                title={webAvailable ? "Tìm trên Google Images và chấm điểm bằng AI" : "Chưa cấu hình SERPAPI_KEY"}
                onClick={() => setMode("web")}
                className={`rounded-md py-2 font-medium transition disabled:cursor-not-allowed disabled:opacity-50 ${
                  mode === "web" ? "bg-white text-brand-700 shadow-sm" : "text-gray-600 hover:text-gray-900"
                }`}
              >
                Trên Web (Google + AI)
              </button>
            </div>
            {mode === "local" ? (
              <>
                <label className="block text-sm font-medium">Danh mục</label>
                <select
                  data-testid="category"
                  className="mt-1 w-full rounded-lg border px-3 py-2"
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                >
                  <option value="auto">Tự động (đoán danh mục)</option>
                  {categories.map((c) => (
                    <option key={c.name} value={c.name}>
                      {c.name} ({c.count})
                    </option>
                  ))}
                </select>
              </>
            ) : (
              <>
                <label className="block text-sm font-medium">Từ khoá gợi ý (tuỳ chọn)</label>
                <input
                  type="text"
                  data-testid="web-query"
                  value={webQuery}
                  onChange={(e) => setWebQuery(e.target.value)}
                  placeholder="Để trống AI tự đoán (vd: nike air max 97 white red)"
                  className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
                />
                <p className="mt-1 text-xs text-gray-500">
                  Mất ~2–5 giây để tải ảnh từ web và xếp hạng lại bằng SigLIP2.
                </p>
              </>
            )}
            <label className="mt-4 block text-sm font-medium">Số kết quả</label>
            <select
              data-testid="topk"
              className="mt-1 w-full rounded-lg border px-3 py-2"
              value={topK}
              onChange={(e) => setTopK(Number(e.target.value))}
            >
              {[10, 20, 30, 50].map((n) => (
                <option key={n} value={n}>
                  {n} sản phẩm
                </option>
              ))}
            </select>
            <label className="mt-4 flex cursor-pointer items-start gap-2 text-sm">
              <input
                type="checkbox"
                data-testid="removebg"
                className="mt-1"
                checked={removeBg}
                disabled={!bgAvailable}
                onChange={(e) => setRemoveBg(e.target.checked)}
              />
              <span>
                <span className="font-medium">Xoá nền</span> trước khi tìm
                <span className="block text-xs text-gray-500">
                  Hữu ích với ảnh chụp thật có nền lộn xộn; chậm hơn ~1 giây.
                </span>
              </span>
            </label>
            <button
              data-testid="search"
              disabled={!file || loading}
              onClick={run}
              className="mt-6 w-full rounded-lg bg-brand-600 px-4 py-3 font-semibold text-white transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:bg-gray-300"
            >
              {loading ? "Đang tìm…" : "🔍 Tìm sản phẩm tương tự"}
            </button>
          </div>
        </section>

        {error && (
          <div role="alert" data-testid="error" className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
            ⚠️ {error}
          </div>
        )}

        {loading && (
          <div data-testid="loading" className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5">
            {Array.from({ length: 10 }).map((_, i) => (
              <div key={i} className="aspect-[3/4] animate-pulse rounded-xl bg-gray-200" />
            ))}
          </div>
        )}

        {!loading && resp && (
          <section className="mt-6" data-testid="results">
            <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
              <h2 className="text-lg font-semibold">Kết quả ({shown.length})</h2>
              <span className="rounded-full bg-orange-100 px-3 py-1 text-brand-700" data-testid="category-used">
                Danh mục: {resp.category_used}
                {resp.auto && ` (tự động · ${(resp.auto.vote_ratio * 100).toFixed(0)}% phiếu)`}
              </span>
              <span className="text-gray-500">{resp.took_ms} ms{resp.remove_bg ? " · đã xoá nền" : ""}</span>
              <div className="ml-auto flex gap-2">
                <select className="rounded-lg border px-2 py-1" value={colour} onChange={(e) => setColour(e.target.value)} data-testid="colour">
                  <option value="">Mọi màu</option>
                  {resColours.map((c) => (
                    <option key={c}>{c}</option>
                  ))}
                </select>
                <select className="rounded-lg border px-2 py-1" value={gender} onChange={(e) => setGender(e.target.value)} data-testid="gender">
                  <option value="">Mọi giới tính</option>
                  {resGenders.map((c) => (
                    <option key={c}>{c}</option>
                  ))}
                </select>
              </div>
            </div>
            {shown.length === 0 ? (
              <p data-testid="empty" className="rounded-lg bg-white p-8 text-center text-gray-500">
                Không có sản phẩm nào phù hợp. Hãy thử bỏ bộ lọc hoặc chọn danh mục khác.
              </p>
            ) : (
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5">
                {shown.map((p) => (
                  <ProductCard key={p.id} p={p} onOpen={setOpen} />
                ))}
              </div>
            )}
            <p className="mt-3 text-xs text-gray-400">
              % là độ tương đồng cosine giữa vector ảnh, không phải độ chính xác. Model: {resp.model}
            </p>
          </section>
        )}

        {!loading && webResp && (
          <section className="mt-6" data-testid="web-results">
            <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
              <h2 className="text-lg font-semibold">Kết quả trên Web ({webResp.count})</h2>
              <span className="rounded-full bg-orange-100 px-3 py-1 text-brand-700">
                Từ khoá: {webResp.query_used}
              </span>
              <span className="text-gray-500">
                {webResp.took_ms} ms{webResp.remove_bg ? " · đã xoá nền" : ""}
              </span>
            </div>
            {webResp.results.length === 0 ? (
              <p className="rounded-lg bg-white p-8 text-center text-gray-500">
                Không tải được kết quả nào từ web. Hãy thử thêm từ khoá cụ thể hơn.
              </p>
            ) : (
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5">
                {webResp.results.map((p, idx) => (
                  <a
                    key={idx}
                    href={p.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="group overflow-hidden rounded-xl border bg-white text-left shadow-sm transition hover:shadow-md"
                  >
                    <div className="relative aspect-square overflow-hidden bg-gray-100">
                      <img
                        src={p.thumb_url}
                        alt={p.title}
                        loading="lazy"
                        className="h-full w-full object-contain transition group-hover:scale-105"
                      />
                      <span
                        title="Độ tương đồng cosine giữa vector ảnh (không phải độ chính xác)"
                        className="absolute right-2 top-2 rounded-full bg-black/70 px-2 py-0.5 text-xs font-medium text-white"
                      >
                        {(p.score * 100).toFixed(1)}%
                      </span>
                    </div>
                    <div className="p-3">
                      <p className="line-clamp-2 min-h-[2.5rem] text-sm font-medium">{p.title}</p>
                      <p className="mt-1 truncate text-xs text-brand-700">{p.source || "Xem trang nguồn"} ↗</p>
                    </div>
                  </a>
                ))}
              </div>
            )}
            <p className="mt-3 text-xs text-gray-400">
              % là độ tương đồng cosine giữa vector ảnh, không phải độ chính xác. Model: {webResp.model}
            </p>
          </section>
        )}

        {!loading && !resp && !webResp && !error && (
          <p className="mt-10 text-center text-gray-500">Hãy tải lên một ảnh sản phẩm để bắt đầu tìm kiếm.</p>
        )}
      </main>

      {open && <ProductModal product={open} onClose={() => setOpen(null)} />}
    </div>
  );
}
