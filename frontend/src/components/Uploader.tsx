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
        className={`cursor-pointer rounded-2xl border-2 border-dashed p-8 text-center transition ${
          drag ? "border-brand-500 bg-brand-50" : "border-gray-300 bg-white hover:border-brand-500"
        }`}
      >
        <div className="text-4xl">📷</div>
        <p className="mt-2 font-medium">Kéo thả ảnh vào đây, bấm để chọn file, hoặc dán ảnh (Ctrl+V)</p>
        <p className="mt-1 text-sm text-gray-500">JPG, PNG, WEBP · tối đa 10 MB</p>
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
          <p className="mb-2 text-sm text-gray-600">Hoặc thử với ảnh mẫu:</p>
          <div className="flex flex-wrap gap-2">
            {samples.map((s) => (
              <button
                key={s.id}
                onClick={() => useSample(s)}
                title={s.name}
                className="h-16 w-16 overflow-hidden rounded-lg border bg-white hover:ring-2 hover:ring-brand-500"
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
