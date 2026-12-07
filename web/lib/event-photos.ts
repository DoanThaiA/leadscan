/** Ảnh sự kiện: kiểu dữ liệu + tiện ích chạy trên trình duyệt (băm SHA-256 tệp, thu nhỏ selfie). */

export interface PhotoItem {
  id: number;
  category: string;
  width: number;
  height: number;
  thumb: string;
  preview: string;
  /** Kết quả tìm bằng selfie */
  score?: number;
  sure?: boolean;
}

export interface PhotoAdminItem extends PhotoItem {
  filename: string;
  status: string;
  error: string;
  face_count: number;
  size: number;
  face_status: string;
  face_error: string;
  downloads: number;
}

export interface PhotoSettings {
  photos_enabled: boolean;
  face_search_until: string | null;
  photo_categories: string[];
}

export interface PhotoStats {
  by_status: Record<string, number>;
  total: number;
  faces: number;
  downloads: number;
  searches: number;
  by_face: Record<string, number>;
  face_until: string;
  face_off: string;
  face_ready: boolean;
  storage_ready: boolean;
}

export interface PhotoAdminList {
  event: { id: number; title: string; slug: string; site: string; status: string };
  settings: PhotoSettings;
  stats: PhotoStats;
  statuses: Record<string, string>;
  face_statuses: Record<string, string>;
  items: PhotoAdminItem[];
  total: number;
  page: number;
  pages: number;
}

export interface Gallery {
  items: PhotoItem[];
  total: number;
  total_all: number;
  page: number;
  pages: number;
  categories: { name: string; count: number }[];
  face_enabled: boolean;
  search_block: string; // "" = tìm bằng selfie được
  event: { slug: string; title: string; starts_at: string | null; venue: string; cover_image: string; face_search_until: string | null };
}

export interface SearchResult {
  items: PhotoItem[];
  sure: number;
  maybe: number;
  many_faces?: boolean;
}

export const PHOTO_STATUS_CLASS: Record<string, string> = {
  uploading: "",
  pending: "s-contacted",
  processing: "s-contacted",
  done: "s-active",
  failed: "s-rejected",
};

export const FACE_STATUS_CLASS: Record<string, string> = {
  pending: "s-contacted",
  done: "s-active",
  failed: "s-rejected",
  off: "",
};

export const fmtPoints = (n: number) => n.toLocaleString("vi-VN");

/** SHA-256 của tệp (hex) — server dùng để bỏ qua ảnh trùng. */
export async function sha256Hex(file: Blob): Promise<string> {
  const buf = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
  return Array.from(new Uint8Array(buf), (b) => b.toString(16).padStart(2, "0")).join("");
}

/**
 * Thu ảnh selfie về cạnh dài ≤ maxSide, JPEG → base64 (không tiền tố).
 * ~150–600 KB base64: lọt giới hạn 5 MB của Nginx cho /api/events/<slug>/photos/search, gửi nhanh trên 4G. Trình duyệt tự xoay theo EXIF khi vẽ lên canvas.
 */
export async function shrinkImage(file: Blob, maxSide = 1024, quality = 0.88): Promise<string> {
  const bmp = await createImageBitmap(file, { imageOrientation: "from-image" } as ImageBitmapOptions).catch(() => null);
  let w: number, h: number, draw: (ctx: CanvasRenderingContext2D, w: number, h: number) => void;
  if (bmp) {
    w = bmp.width;
    h = bmp.height;
    draw = (ctx, cw, ch) => ctx.drawImage(bmp, 0, 0, cw, ch);
  } else {
    // trình duyệt không giải mã được bằng createImageBitmap (vd HEIC trên máy tính) → thử <img>
    const url = URL.createObjectURL(file);
    try {
      const img = await new Promise<HTMLImageElement>((ok, fail) => {
        const i = new Image();
        i.onload = () => ok(i);
        i.onerror = () => fail(new Error("Không đọc được ảnh. Hãy chọn ảnh JPG hoặc PNG."));
        i.src = url;
      });
      w = img.naturalWidth;
      h = img.naturalHeight;
      draw = (ctx, cw, ch) => ctx.drawImage(img, 0, 0, cw, ch);
    } finally {
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    }
  }
  const s = Math.min(1, maxSide / Math.max(w, h));
  const cw = Math.max(1, Math.round(w * s));
  const ch = Math.max(1, Math.round(h * s));
  const canvas = document.createElement("canvas");
  canvas.width = cw;
  canvas.height = ch;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Trình duyệt không hỗ trợ xử lý ảnh.");
  draw(ctx, cw, ch);
  return canvas.toDataURL("image/jpeg", quality).split(",", 2)[1];
}

/** Chạy hàm cho từng phần tử với tối đa `limit` việc song song. */
export async function pool<T>(items: T[], limit: number, fn: (item: T, i: number) => Promise<void>): Promise<void> {
  let next = 0;
  const worker = async () => {
    while (next < items.length) {
      const i = next++;
      await fn(items[i], i);
    }
  };
  await Promise.all(Array.from({ length: Math.min(limit, items.length) }, worker));
}
