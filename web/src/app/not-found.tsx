import { Footer } from "@/components/Footer";
import { ToneShell } from "@/components/ToneShell";

export default function NotFound() {
  return (
    <ToneShell tone="joyful">
      <main className="plain">
        <div className="wrap">
          <h1 className="plain-title">Cette page n&apos;existe pas</h1>
          <p className="lead">Le lien est peut-être incomplet, ou l&apos;événement n&apos;est plus publié. Demandez à la personne qui vous a invité de vous renvoyer le lien.</p>
        </div>
      </main>
      <Footer />
    </ToneShell>
  );
}
