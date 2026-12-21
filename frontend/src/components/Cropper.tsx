import { useEffect, useRef, useState } from "react";
import ReactCrop, { type Crop, type PixelCrop } from "react-image-crop";

interface Props {
  src: string;
  onChange: (getBlob: (() => Promise<Blob | null>) | null) => void;
}

/** Cắt vùng cần tìm. Nếu không chọn vùng, dùng nguyên ảnh. */
export default function Cropper({ src, onChange }: Props) {
  const img = useRef<HTMLImageElement>(null);
  const [crop, setCrop] = useState<Crop>();
  const [done, setDone] = useState<PixelCrop>();

  useEffect(() => {
    setCrop(undefined);
    setDone(undefined);
  }, [src]);

  useEffect(() => {
    if (!done || done.width < 8 || done.height < 8 || !img.current) {
      onChange(null);
      return;
    }
    const el = img.current;
    onChange(
      () =>
        new Promise<Blob | null>((resolve) => {
          const sx = el.naturalWidth / el.width;
          const sy = el.naturalHeight / el.height;
          const c = document.createElement("canvas");
          c.width = Math.round(done.width * sx);
          c.height = Math.round(done.height * sy);
          c.getContext("2d")!.drawImage(el, done.x * sx, done.y * sy, done.width * sx, done.height * sy, 0, 0, c.width, c.height);
          c.toBlob((b) => resolve(b), "image/png");
        })
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [done]);

  return (
    <div>
      <ReactCrop crop={crop} onChange={(c) => setCrop(c)} onComplete={(c) => setDone(c)} keepSelection>
        <img ref={img} src={src} alt="Ảnh cần tìm" className="h-72 w-auto max-w-full rounded-lg object-contain" data-testid="preview" />
      </ReactCrop>
      <p className="mt-2 text-xs text-gray-500">
        {done && done.width >= 8 ? "Sẽ tìm theo vùng đã chọn." : "Kéo chuột trên ảnh để chọn vùng cần tìm (tuỳ chọn)."}
      </p>
      {crop && (
        <button
          className="mt-1 text-xs text-brand-600 underline"
          onClick={() => {
            setCrop(undefined);
            setDone(undefined);
          }}
        >
          Bỏ vùng chọn
        </button>
      )}
    </div>
  );
}
