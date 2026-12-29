import { useRef, useState } from "react";
import type { Product } from "../types";

interface Props {
  samples: Product[];
  onFile: (f: File) => void;
}

export default function Uploader({ samples, onFile }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);

  const useSample = async (p: Product) => {
    const blob = await (await fetch(p.image_url)).blob();
    onFile(new File([blob], `${p.id}.jpg`, { type: blob.type || "image/jpeg" }));
  };

  return (
    <div>
      <div
        role="button"
        tabIndex={0}
        data-testid="dropzone"
        onClick={() => input.current?.click()}
        onKeyDown={(e) => e.key === "Enter" && input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setDrag(true);
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDrag(false);
          const f = e.dataTransfer.files?.[0];
          if (f) onFile(f);
        }}
        className={`group flex min-h-[260px] cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed p-8 text-center transition-all duration-200 ${
          drag
            ? "scale-[1.01] border-orange-500 bg-orange-50/70 shadow-inner"
            : "border-slate-200 bg-slate-50/60 hover:border-orange-400 hover:bg-orange-50/30"
        }`}
      >
        <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-orange-500 to-rose-500 text-white shadow-md shadow-orange-500/20 transition-transform duration-200 group-hover:scale-105">
          <svg className="h-7 w-7" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.8}>
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              d="M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5m-13.5-9L12 3m0 0l4.5 4.5M12 3v13.5"
            />
          </svg>
        </div>
        <p className="text-sm font-semibold text-slate-800 sm:text-base">
          Kéo thả ảnh vào đây hoặc <span className="text-orange-600 underline decoration-orange-300 underline-offset-2">chọn từ máy</span>
        </p>
        <p className="mt-1.5 text-xs text-slate-500">Hỗ trợ dán trực tiếp từ clipboard (Ctrl + V)</p>
        <div className="mt-4 flex flex-wrap justify-center gap-1.5">
          {["JPG", "PNG", "WEBP", "Tối đa 10 MB"].map((tag) => (
            <span key={tag} className="rounded-full bg-white px-2.5 py-0.5 text-[11px] font-medium text-slate-500 ring-1 ring-slate-200/80">
              {tag}
            </span>
          ))}
        </div>
        <input
          ref={input}
          type="file"
          accept="image/jpeg,image/png,image/webp"
          data-testid="file-input"
          className="hidden"
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) onFile(f);
            e.target.value = "";
          }}
        />
      </div>
      {samples.length > 0 && (
        <div className="mt-4">
          <p className="mb-2 text-xs font-medium text-slate-500">Hoặc thử nhanh với ảnh mẫu:</p>
          <div className="flex flex-wrap gap-2">
            {samples.map((s) => (
              <button
                key={s.id}
                onClick={() => useSample(s)}
                title={s.name}
                className="h-14 w-14 overflow-hidden rounded-xl border border-slate-200 bg-white transition hover:ring-2 hover:ring-orange-500"
              >
                <img src={s.thumb_url} alt={s.name} className="h-full w-full object-cover" />
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
