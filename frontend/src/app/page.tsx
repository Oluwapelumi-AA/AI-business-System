import { redirect } from "next/navigation";

// The app has no public landing page yet; "/" goes to the workspace (or to log in).
export default function Home() {
  redirect("/app");
}
