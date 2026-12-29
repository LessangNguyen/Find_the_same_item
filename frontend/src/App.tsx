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
    <div className="min-h-screen bg-gradient-to-b from-slate-50 via-white to-slate-100/80">
      <header className="sticky top-0 z-20 border-b border-slate-200/80 bg-white/85 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3.5 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-orange-500 to-rose-500 text-white shadow-sm shadow-orange-500/30">
              <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-4.35-4.35M10.5 18a7.5 7.5 0 100-15 7.5 7.5 0 000 15z" />
              </svg>
            </div>
            <div>
              <h1 className="text-base font-bold tracking-tight text-slate-900 sm:text-lg">
                Tìm sản phẩm bằng hình ảnh
              </h1>
              <p className="hidden text-xs text-slate-500 sm:block">
                Nhận diện mẫu bằng AI · Đối chiếu trực tiếp từ Web
              </p>
            </div>
          </div>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-700 ring-1 ring-emerald-200/70">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
            AI Visual Search
          </span>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
        <section className="grid gap-8 rounded-3xl border border-slate-200/80 bg-white p-5 shadow-xl shadow-slate-200/40 md:grid-cols-12 md:p-8">
          <div className="md:col-span-7">
            <div className="mb-4 flex items-center gap-2.5">
              <span className="flex h-6 w-6 items-center justify-center rounded-full bg-orange-100 text-xs font-bold text-orange-700">
                1
              </span>
              <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-700">Ảnh sản phẩm cần tìm</h2>
            </div>
            {file && previewUrl ? (
              <div className="rounded-2xl border border-slate-200/80 bg-slate-50/70 p-4">
                <div className="flex justify-center">
                  <Cropper src={previewUrl} onChange={(g) => (getCrop.current = g)} />
                </div>
                <div className="mt-3 flex items-center justify-between border-t border-slate-200/70 pt-3">
                  <span className="truncate text-xs text-slate-500">{file.name}</span>
                  <button
                    className="rounded-lg px-2.5 py-1 text-xs font-medium text-slate-600 transition hover:bg-slate-200/70 hover:text-slate-900"
                    onClick={() => setFile(null)}
                  >
                    Đổi ảnh khác
                  </button>
                </div>
              </div>
            ) : (
              <Uploader samples={[]} onFile={pick} />
            )}
          </div>

          <div className="flex flex-col justify-between md:col-span-5">
            <div className="space-y-5">
              <div className="flex items-center gap-2.5">
                <span className="flex h-6 w-6 items-center justify-center rounded-full bg-orange-100 text-xs font-bold text-orange-700">
                  2
                </span>
                <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-700">Tuỳ chọn tìm kiếm</h2>
              </div>

              <div>
                <label className="block text-sm font-medium text-slate-700">Từ khoá gợi ý (tuỳ chọn)</label>
                <input
                  type="text"
                  data-testid="web-query"
                  value={webQuery}
                  onChange={(e) => setWebQuery(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && file && !loading && webAvailable && run()}
                  placeholder="Để trống để AI tự nhận diện mẫu"
                  className="mt-1.5 w-full rounded-xl border border-slate-200 bg-slate-50/60 px-3.5 py-2.5 text-sm text-slate-900 placeholder-slate-400 outline-none transition focus:border-orange-400 focus:bg-white focus:ring-4 focus:ring-orange-500/10"
                />
                <p className="mt-1.5 text-xs text-slate-500">
                  Gõ thêm tên hãng/mã nếu muốn thu hẹp phạm vi; bỏ trống AI sẽ tự đọc từ ảnh.
                </p>
              </div>

              <div>
                <label className="block text-sm font-medium text-slate-700">Số lượng kết quả</label>
                <select
                  data-testid="topk"
                  className="mt-1.5 w-full rounded-xl border border-slate-200 bg-slate-50/60 px-3.5 py-2.5 text-sm text-slate-900 outline-none transition focus:border-orange-400 focus:bg-white focus:ring-4 focus:ring-orange-500/10"
                  value={topK}
                  onChange={(e) => setTopK(Number(e.target.value))}
                >
                  {[10, 20, 30].map((n) => (
                    <option key={n} value={n}>
                      {n} sản phẩm tương tự nhất
                    </option>
                  ))}
                </select>
              </div>

              <label className="flex cursor-pointer items-center justify-between gap-3 rounded-2xl border border-slate-200/80 bg-slate-50/70 p-3.5 transition hover:border-slate-300">
                <div>
                  <span className="block text-sm font-medium text-slate-800">Xoá nền tự động</span>
                  <span className="block text-xs text-slate-500">Tách sản phẩm khỏi nền lộn xộn (~1s)</span>
                </div>
                <span className="relative inline-flex items-center">
                  <input
                    type="checkbox"
                    data-testid="removebg"
                    className="peer sr-only"
                    checked={removeBg}
                    disabled={!bgAvailable}
                    onChange={(e) => setRemoveBg(e.target.checked)}
                  />
                  <span className="h-6 w-11 rounded-full bg-slate-300 transition peer-checked:bg-orange-500 peer-disabled:opacity-40" />
                  <span className="absolute left-0.5 h-5 w-5 rounded-full bg-white shadow transition-transform peer-checked:translate-x-5" />
                </span>
              </label>

              {!webAvailable && (
                <p className="rounded-xl bg-red-50 px-3 py-2 text-xs font-medium text-red-600">
                  Chưa cấu hình SERPAPI_KEY trong file .env.
                </p>
              )}
            </div>

            <button
              data-testid="search"
              disabled={!file || loading || !webAvailable}
              onClick={run}
              className="mt-6 flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-orange-500 to-rose-500 px-5 py-3.5 text-sm font-semibold text-white shadow-lg shadow-orange-500/25 transition hover:brightness-105 active:scale-[0.99] disabled:cursor-not-allowed disabled:from-slate-300 disabled:to-slate-300 disabled:shadow-none"
            >
              {loading ? (
                <>
                  <svg className="h-4 w-4 animate-spin" viewBox="0 0 24 24" fill="none">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z" />
                  </svg>
                  Đang nhận diện & tìm trên Web…
                </>
              ) : (
                <>
                  <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-4.35-4.35M10.5 18a7.5 7.5 0 100-15 7.5 7.5 0 000 15z" />
                  </svg>
                  Tìm sản phẩm tương tự
                </>
              )}
            </button>
          </div>
        </section>

        {error && (
          <div
            role="alert"
            data-testid="error"
            className="mt-5 flex items-center gap-2.5 rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
          >
            <svg className="h-5 w-5 shrink-0 text-red-500" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m9-.75a9 9 0 11-18 0 9 9 0 0118 0zm-9 3.75h.008v.008H12v-.008z" />
            </svg>
            <span>{error}</span>
          </div>
        )}

        {loading && (
          <div data-testid="loading" className="mt-8 grid grid-cols-2 gap-4 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5">
            {Array.from({ length: 10 }).map((_, i) => (
              <div key={i} className="overflow-hidden rounded-2xl border border-slate-200/70 bg-white p-3">
                <div className="aspect-square animate-pulse rounded-xl bg-slate-200/80" />
                <div className="mt-3 h-3.5 w-4/5 animate-pulse rounded bg-slate-200/80" />
                <div className="mt-2 h-3 w-1/2 animate-pulse rounded bg-slate-100" />
              </div>
            ))}
          </div>
        )}

        {!loading && webResp && (
          <section className="mt-8" data-testid="web-results">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2.5">
                <h2 className="text-lg font-bold text-slate-900">Kết quả tương tự ({webResp.count})</h2>
                <span className="inline-flex items-center gap-1.5 rounded-full border border-orange-200/80 bg-orange-50 px-3 py-1 text-xs font-medium text-orange-700">
                  Từ khoá: {webResp.query_used}
                </span>
                {webResp.remove_bg && (
                  <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600">
                    Đã xoá nền
                  </span>
                )}
              </div>
              <span className="text-xs font-medium text-slate-400">{webResp.took_ms} ms</span>
            </div>

            {webResp.results.length === 0 ? (
              <div data-testid="empty" className="rounded-2xl border border-slate-200/80 bg-white p-10 text-center text-sm text-slate-500">
                Không tải được kết quả phù hợp từ web. Hãy thử thêm từ khoá cụ thể hơn.
              </div>
            ) : (
              <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5">
                {webResp.results.map((p, idx) => (
                  <a
                    key={idx}
                    href={p.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="group flex flex-col overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-sm transition-all duration-200 hover:-translate-y-1 hover:border-orange-300/80 hover:shadow-lg hover:shadow-slate-200/60"
                  >
                    <div className="relative aspect-square overflow-hidden bg-slate-50 p-2">
                      <img
                        src={p.thumb_url}
                        alt={p.title}
                        loading="lazy"
                        className="h-full w-full rounded-xl object-contain transition-transform duration-300 group-hover:scale-105"
                      />
                      <span
                        title="Độ tương đồng cosine giữa vector ảnh (không phải độ chính xác)"
                        className="absolute right-2.5 top-2.5 rounded-full bg-slate-900/75 px-2.5 py-0.5 text-[11px] font-semibold text-white backdrop-blur-sm"
                      >
                        {(p.score * 100).toFixed(1)}%
                      </span>
                    </div>
                    <div className="flex flex-1 flex-col justify-between p-3.5">
                      <p className="line-clamp-2 text-sm font-medium leading-snug text-slate-800 group-hover:text-orange-600">
                        {p.title}
                      </p>
                      <div className="mt-2.5 flex items-center justify-between text-xs text-slate-400">
                        <span className="truncate font-medium text-slate-600">{p.source || "Trang nguồn"}</span>
                        <span className="shrink-0 text-orange-500 transition-transform group-hover:translate-x-0.5">↗</span>
                      </div>
                    </div>
                  </a>
                ))}
              </div>
            )}
            <p className="mt-4 text-xs text-slate-400">
              * % thể hiện độ tương đồng cosine giữa vector ảnh (không phải độ chính xác tuyệt đối). Model: {webResp.model}
            </p>
          </section>
        )}

        {!loading && !webResp && !error && (
          <p className="mt-10 text-center text-sm text-slate-400">
            Tải lên hoặc dán một bức ảnh sản phẩm ở trên để bắt đầu tìm kiếm.
          </p>
        )}
      </main>
    </div>
  );
}
