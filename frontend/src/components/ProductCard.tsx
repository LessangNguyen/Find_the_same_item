import type { Product } from "../types";

export default function ProductCard({ p, onOpen }: { p: Product; onOpen: (p: Product) => void }) {
  return (
    <button
      onClick={() => onOpen(p)}
      data-testid="product-card"
      className="group overflow-hidden rounded-xl border bg-white text-left shadow-sm transition hover:shadow-md"
    >
      <div className="relative aspect-square overflow-hidden bg-gray-100">
        <img src={p.thumb_url} alt={p.name} loading="lazy" className="h-full w-full object-contain transition group-hover:scale-105" />
        {p.score !== undefined && (
          <span
            title="Độ tương đồng cosine giữa vector ảnh (không phải độ chính xác)"
            className="absolute right-2 top-2 rounded-full bg-black/70 px-2 py-0.5 text-xs font-medium text-white"
          >
            {(p.score * 100).toFixed(1)}%
          </span>
        )}
      </div>
      <div className="p-3">
        <p className="line-clamp-2 min-h-[2.5rem] text-sm font-medium">{p.name}</p>
        <p className="mt-1 text-xs text-gray-500">
          {p.category} · {p.article_type}
        </p>
        <p className="text-xs text-gray-500">
          {p.colour ?? "—"} · {p.gender ?? "—"}
        </p>
      </div>
    </button>
  );
}
