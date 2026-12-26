"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
export function Breadcrumbs() {
  const parts = usePathname().split("/").filter(Boolean);
  return (
    <nav className="breadcrumbs" aria-label="Breadcrumbs">
      <Link prefetch={false} href="/overview">
        Gateway
      </Link>
      {parts.map((part, index) =>
        index === 2 && part === "teams" ? null : (
          <span key={index}>
            {" "}
            /{" "}
            <Link prefetch={false} href={"/" + parts.slice(0, index + 1).join("/")}>
              {index === 0 && part === "orgs" ? "Organisations" : decodeURIComponent(part)}
            </Link>
          </span>
        ),
      )}
    </nav>
  );
}
