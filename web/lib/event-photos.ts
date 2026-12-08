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
  event: { id: number; title: string; slug: string; site: string; status: string; photo_shared: boolean };
  /** Sự kiện cùng tên + cùng ngày ở các trang dùng chung bộ ảnh này; [] = không dùng chung. */
  group: PhotoGroupMember[];
  settings: PhotoSettings;
  stats: PhotoStats;
  statuses: Record<string, string>;
  face_statuses: Record<string, string>;
  sources: PhotoSource[];
  gdrive_ready: boolean;
  gdrive_account: string; // email service account — chia sẻ thư mục riêng tư cho email này; "" = dùng API key
  items: PhotoAdminItem[];
  total: number;
  page: number;
  pages: number;
}

export interface PhotoGroupMember {
  id: number;
  site: string;
  site_name: string;
  title: string;
  slug: string;
  status: string;
  owner: boolean; // sự kiện giữ ảnh (thư mục R2 của nhóm)
  current: boolean; // sự kiện đang mở
}

/** Thư mục Google Drive đã dán link (lấy ảnh / đồng bộ lại). */
export interface PhotoSource {
  id: number;
  kind: string;
  url: string;
  name: string;
  category: string;
  split_subfolders: boolean;
  status: "queued" | "running" | "done" | "failed";
  error: string;
  found: number;
  added: number;
  skipped: number;
  failed: number;
  failures: { id: string; name: string; error: string }[];
  started_at: string | null;
  finished_at: string | null;
}

/** Kết quả "Kiểm tra" link Drive — chưa lấy ảnh nào. */
export interface DriveCheck {
  folder_id: string;
  name: string;
  images: number;
  new: number;
  existing: number;
  oversize: number;
  other: number;
  new_size: number;
  root: number;
  subfolders: { name: string; count: number }[];
  source_id: number | null;
  max_mb: number;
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

export const fmtBytes = (n: number) =>
  n >= 1024 ** 3 ? `${(n / 1024 ** 3).toFixed(1)} GB` : n >= 1024 ** 2 ? `${(n / 1024 ** 2).toFixed(0)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`;

const IMAGE_EXT = /\.(jpe?g|png|webp)$/i;
const IMAGE_MIME: Record<string, string> = { jpg: "image/jpeg", jpeg: "image/jpeg", png: "image/png", webp: "image/webp" };
const JUNK = /^(\.|__MACOSX$|Thumbs\.db$|desktop\.ini$)/i;

/** 1 tệp ảnh kèm đường dẫn thư mục con (tính từ thư mục đã chọn / kéo thả). */
export type PickedFile = { file: File; dir: string[] };

/** Ảnh JPG / PNG / WebP — theo loại tệp, máy không nhận ra loại thì theo đuôi. */
export function isPhoto(f: File): boolean {
  return f.type ? f.type in { "image/jpeg": 1, "image/png": 1, "image/webp": 1 } : IMAGE_EXT.test(f.name);
}

export function photoMime(f: File): string {
  return f.type || IMAGE_MIME[f.name.split(".").pop()?.toLowerCase() ?? ""] || "image/jpeg";
}

/** Tệp từ <input webkitdirectory>: webkitRelativePath = "Thư mục/Con/a.jpg" → dir = ["Con"] (bỏ tên thư mục gốc). */
export function fromDirectoryInput(list: FileList): PickedFile[] {
  return Array.from(list)
    .map((file) => {
      const parts = (file.webkitRelativePath || file.name).split("/");
      return { file, dir: parts.slice(1, -1) };
    })
    .filter((p) => !p.dir.some((d) => JUNK.test(d)) && !JUNK.test(p.file.name));
}

/** Kéo thả: tệp lẻ + thư mục (đọc đệ quy). Kéo 1 thư mục → bỏ tên thư mục đó; kéo nhiều thư mục → giữ tên từng thư mục
 *  (mỗi thư mục là 1 thư mục con cấp 1). */
export async function fromDrop(dt: DataTransfer): Promise<PickedFile[]> {
  const entries = Array.from(dt.items)
    .filter((i) => i.kind === "file")
    .map((i) => i.webkitGetAsEntry?.())
    .filter((e): e is FileSystemEntry => !!e);
  if (!entries.length) return Array.from(dt.files).map((file) => ({ file, dir: [] }));
  const dirs = entries.filter((e) => e.isDirectory);
  const keepTop = dirs.length > 1;
  const out: PickedFile[] = [];
  for (const e of entries) {
    if (JUNK.test(e.name)) continue;
    if (e.isFile) out.push({ file: await entryFile(e as FileSystemFileEntry), dir: [] });
    else await walkDir(e as FileSystemDirectoryEntry, keepTop ? [e.name] : [], out);
  }
  return out;
}

async function walkDir(dir: FileSystemDirectoryEntry, path: string[], out: PickedFile[]): Promise<void> {
  const reader = dir.createReader();
  for (;;) {
    // readEntries trả từng đợt (Chrome: tối đa 100) → đọc tới khi rỗng
    const batch = await new Promise<FileSystemEntry[]>((res, rej) => reader.readEntries(res, rej));
    if (!batch.length) break;
    for (const e of batch) {
      if (JUNK.test(e.name)) continue;
      if (e.isFile) out.push({ file: await entryFile(e as FileSystemFileEntry), dir: path });
      else await walkDir(e as FileSystemDirectoryEntry, [...path, e.name], out);
    }
  }
}

function entryFile(e: FileSystemFileEntry): Promise<File> {
  return new Promise((res, rej) => e.file(res, rej));
}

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
