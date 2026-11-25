import { ToneShell } from "@/components/ToneShell";
import { Footer } from "@/components/Footer";

export default function Home() {
  return (
    <ToneShell tone="joyful">
      <main className="plain">
        <div className="wrap">
          <h1 className="plain-title">eventAfrik</h1>
          <p className="lead">Vous avez reçu une invitation ? Ouvrez le lien que l&apos;on vous a envoyé sur WhatsApp : il vous mène directement à votre page.</p>
          <p className="muted">Pour organiser un mariage, un baptême ou un hommage, utilisez l&apos;application eventAfrik.</p>
        </div>
      </main>
      <Footer />
    </ToneShell>
  );
}
