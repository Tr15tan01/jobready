import { SessionDetail } from "@/components/session-detail";

export const metadata = { title: "Session report" };

export default async function SessionPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <SessionDetail id={id} />;
}
