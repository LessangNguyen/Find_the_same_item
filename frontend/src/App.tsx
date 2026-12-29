import { useCallback, useEffect, useRef, useState } from "react";
import { getHealth, searchWeb } from "./api";
import Cropper from "./components/Cropper";
import Uploader from "./components/Uploader";
import type { WebSearchResponse } from "./types";

const MAX_BYTES = 10 * 1024 * 1024;
const TYPES = ["image/jpeg", "image/png", "image/webp"];

export default function App() {
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState("");
  const getCrop = useRef<(() => Promise<Blob | null>) | null>(null);
  const [topK, setTopK] = useState(20);
  const [removeBg, setRemoveBg] = useState(false);
  const [bgAvailable, setBgAvailable] = useState(true);
  const [webAvailable, setWebAvailable] = useState(true);
  const [webQuery, setWebQuery] = useState("");
  const [webResp, setWebResp] = useState<WebSearchResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    getHealth()
      .then((h) => {
        setRemoveBg(h.remove_bg_default);
        setBgAvailable(h.remove_bg_available);
        setWebAvailable(h.web_search_available);
      })
      .catch((e: Error) => setError(e.message));
  }, []);

  const pick = useCallback((f: File) => {
    setError("");
    if (!TYPES.includes(f.type)) return setError("Chỉ nhận ảnh JPG, PNG hoặc WEBP.");
    if (f.size > MAX_BYTES) return setError("Ảnh vượt quá 10 MB.");
    setFile(f);
    setWebResp(null);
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
      const wr = await searchWeb(cropped ?? file, webQuery, topK, removeBg);
      setWebResp(wr);
    } catch (e) {
      setWebResp(null);
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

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
              <Uploader samples={[]} onFile={pick} />
            )}
          </div>
          <div>
            <h2 className="mb-3 font-semibold">2. Tuỳ chọn tìm kiếm</h2>
            <label className="block text-sm font-medium">Từ khoá gợi ý (tuỳ chọn)</label>
            <input
              type="text"
              data-testid="web-query"
              value={webQuery}
              onChange={(e) => setWebQuery(e.target.value)}
              placeholder="Để trống AI tự nhận diện mẫu sản phẩm"
              className="mt-1 w-full rounded-lg border px-3 py-2 text-sm"
            />
            <p className="mt-1 text-xs text-gray-500">
              AI tự nhận diện tên mẫu, tìm trên Google Images và xếp hạng lại theo độ giống hình ảnh.
            </p>
            <label className="mt-4 block text-sm font-medium">Số kết quả</label>
            <select
              data-testid="topk"
              className="mt-1 w-full rounded-lg border px-3 py-2"
              value={topK}
              onChange={(e) => setTopK(Number(e.target.value))}
            >
              {[10, 20, 30].map((n) => (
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
            {!webAvailable && (
              <p className="mt-3 text-xs text-red-600">Chưa cấu hình SERPAPI_KEY trong .env.</p>
            )}
            <button
              data-testid="search"
              disabled={!file || loading || !webAvailable}
              onClick={run}
              className="mt-6 w-full rounded-lg bg-brand-600 px-4 py-3 font-semibold text-white transition hover:bg-brand-700 disabled:cursor-not-allowed disabled:bg-gray-300"
            >
              {loading ? "Đang tìm trên Web…" : "🔍 Tìm sản phẩm tương tự"}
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

        {!loading && webResp && (
          <section className="mt-6" data-testid="web-results">
            <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
              <h2 className="text-lg font-semibold">Kết quả ({webResp.count})</h2>
              <span className="rounded-full bg-orange-100 px-3 py-1 text-brand-700">
                Từ khoá: {webResp.query_used}
              </span>
              <span className="text-gray-500">
                {webResp.took_ms} ms{webResp.remove_bg ? " · đã xoá nền" : ""}
              </span>
            </div>
            {webResp.results.length === 0 ? (
              <p data-testid="empty" className="rounded-lg bg-white p-8 text-center text-gray-500">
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

        {!loading && !webResp && !error && (
          <p className="mt-10 text-center text-gray-500">Hãy tải lên một ảnh sản phẩm để bắt đầu tìm kiếm.</p>
        )}
      </main>
    </div>
  );
}
