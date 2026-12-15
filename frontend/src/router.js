// A tiny hash router (#/records/3). Hash URLs work on any static host
// without server rewrites, and need no extra library.
import { useEffect, useState } from "react";

// "#/records/4/" or "#records/4?x" -> "/records/4"
const currentPath = () => {
  let path = window.location.hash.replace(/^#/, "").split("?")[0];
  if (!path.startsWith("/")) path = `/${path}`;
  if (path.length > 1) path = path.replace(/\/+$/, "");
  return path;
};

export function useRoute() {
  const [path, setPath] = useState(currentPath);
  useEffect(() => {
    const onChange = () => {
      setPath(currentPath());
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return path;
}

export function navigate(path) {
  if (window.location.hash === `#${path}`) {
    // Already there: tell the app anyway, so the page still updates
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  } else {
    window.location.hash = path;
  }
}

// "/records/12" -> { page: "record", id: 12 }
export function matchRoute(path) {
  if (path === "/" || path === "") return { page: "weather" };
  if (path === "/records") return { page: "records" };
  if (path === "/about") return { page: "about" };
  if (path === "/database") return { page: "database" };
  const match = path.match(/^\/records\/(\d+)$/);
  if (match) return { page: "record", id: Number(match[1]) };
  return { page: "notFound" };
}