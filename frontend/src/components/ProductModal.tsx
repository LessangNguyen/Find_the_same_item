import { useEffect, useState } from "react";
import { getSimilar } from "../api";
import type { Product } from "../types";
import ProductCard from "./ProductCard";

export default function ProductModal({ product, onClose }: { product: Product; onClose: () => void }) {
  const [current, setCurrent] = useState(product);
  const [similar, setSimilar] = useState<Product[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError("");
    getSimilar(current.id)
      .then((r) => alive && setSimilar(r.results))
      .catch((e: Error) => alive && setError(e.message))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [current.id]);

  useEffect(() => {
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [onClose]);

  const rows: [string, string | number | null][] = [
    ["Danh mục", current.category],
    ["Loại", current.article_type],
    ["Màu", current.colour],
    ["Giới tính", current.gender],
    ["Mùa", current.season],
    ["Năm", current.year],
    ["Mục đích", current.usage],
    ["Mã sản phẩm", current.id],
  ];

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/50 p-2 sm:p-6" onClick={onClose}>
      <div className="w-full max-w-4xl rounded-2xl bg-white p-4 sm:p-6" onClick={(e) => e.stopPropagation()} data-testid="modal">
        <div className="flex justify-between gap-4">
          <h2 className="text-lg font-semibold">{current.name}</h2>
          <button onClick={onClose} aria-label="Đóng" className="text-2xl leading-none text-gray-500 hover:text-black">
            ×
          </button>
        </div>
        <div className="mt-4 grid gap-4 sm:grid-cols-2">
          <img src={current.image_url} alt={current.name} className="max-h-96 w-full rounded-lg bg-gray-100 object-contain" />
          <dl className="grid grid-cols-[auto_1fr] content-start gap-x-4 gap-y-2 text-sm">
            {rows.map(([k, v]) => (
              <div key={k} className="contents">
                <dt className="text-gray-500">{k}</dt>
                <dd className="font-medium">{v ?? "—"}</dd>
              </div>
            ))}
            {current.score !== undefined && (
              <div className="contents">
                <dt className="text-gray-500">Tương đồng (cosine)</dt>
                <dd className="font-medium">{(current.score * 100).toFixed(1)}%</dd>
              </div>
            )}
          </dl>
        </div>
        <h3 className="mb-3 mt-6 font-semibold">Sản phẩm tương tự</h3>
        {loading && <p className="text-sm text-gray-500">Đang tải…</p>}
        {error && <p className="text-sm text-red-600">{error}</p>}
        {!loading && !error && similar.length === 0 && <p className="text-sm text-gray-500">Không có sản phẩm tương tự.</p>}
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4">
          {similar.map((s) => (
            <ProductCard key={s.id} p={s} onOpen={setCurrent} />
          ))}
        </div>
      </div>
    </div>
  );
}
