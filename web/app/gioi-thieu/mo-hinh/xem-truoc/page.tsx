"use client";

import "../model.css";

import { Component, type ReactNode, useEffect, useState } from "react";

import ModelPage from "@/components/pages/ModelPage";
import { PREVIEW_KEY, type PageDoc } from "@/lib/site-page";

/** Xem trước bản nháp trong trình sửa quản trị (khung iframe): bản nháp nằm ở localStorage, cập nhật khi admin gõ. */
export default function ModelPreview() {
  const [doc, setDoc] = useState<PageDoc | null>(null);
  const [missing, setMissing] = useState(false);
  const [ver, setVer] = useState(0); // đổi khi có bản nháp mới → Guard thử hiển thị lại sau lỗi

  useEffect(() => {
    const key = PREVIEW_KEY("mo-hinh");
    const read = () => {
      try {
        const raw = localStorage.getItem(key);
        if (!raw) return setMissing(true);
        setDoc(JSON.parse(raw) as PageDoc);
        setVer((v) => v + 1);
        setMissing(false);
      } catch {
        setMissing(true);
      }
    };
    read();
    const onStorage = (e: StorageEvent) => { if (e.key === key) read(); };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  if (missing) {
    return (
      <div style={{ padding: "80px 20px", textAlign: "center", color: "var(--muted)" }}>
        Chưa có bản nháp để xem trước. Mở trình sửa ở <a href="/admin/trang/mo-hinh" style={{ color: "var(--blue)" }}>Quản trị › Trang Mô hình</a>.
      </div>
    );
  }
  if (!doc) return null;
  return (
    <Guard ver={ver}>
      <ModelPage doc={doc} preview />
    </Guard>
  );
}

/** Bản nháp sửa tay (tab JSON) có thể thiếu trường → không để cả khung xem trước trắng trơn */
class Guard extends Component<{ ver: number; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  componentDidUpdate(prev: { ver: number }) {
    if (prev.ver !== this.props.ver && this.state.failed) this.setState({ failed: false });
  }
  render() {
    return this.state.failed
      ? <div style={{ padding: "80px 20px", textAlign: "center", color: "var(--muted)" }}>Bản nháp chưa đủ dữ liệu để hiển thị — kiểm tra lại tab JSON.</div>
      : this.props.children;
  }
}
