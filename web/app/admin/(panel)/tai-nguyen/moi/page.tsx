"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { useAdmin } from "@/components/admin/AdminContext";
import ResourceForm from "@/components/admin/resources/ResourceForm";
import { Icon, Skeleton } from "@/components/admin/ui";
import { api, errMsg } from "@/lib/admin/api";
import type { ResourceAdmin, ResourceMeta } from "@/lib/resources-admin";

export default function NewResourcePage() {
  const router = useRouter();
  const { can } = useAdmin();
  const [meta, setMeta] = useState<ResourceMeta | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    document.title = "Thêm tài liệu · Thư viện tài nguyên";
    api.get<ResourceMeta>("/resources/meta").then(setMeta, (e) => setError(errMsg(e)));
  }, []);

  return (
    <>
      <Link href="/admin/tai-nguyen" className="muted" style={{ display: "inline-flex", gap: 6, alignItems: "center", marginBottom: 10 }}><Icon name="back" size={16} /> Thư viện tài nguyên</Link>
      <div className="adm-head"><div><h1>Thêm tài liệu</h1><p>Lưu “Bản nháp” để soạn tiếp; sau lần lưu đầu sẽ tải được tệp (slide, mẫu, báo cáo).</p></div></div>
      {error ? <div className="adm-alert">{error}</div> : !meta ? <Skeleton h={400} /> : (
        <ResourceForm
          meta={meta}
          canPublish={can("resources.publish")}
          submitLabel="Lưu tài liệu"
          onSubmit={async (body) => {
            const r = await api.post<ResourceAdmin>("/resources", body);
            router.replace(`/admin/tai-nguyen/${r.id}?saved=1`);
          }}
        />
      )}
    </>
  );
}
