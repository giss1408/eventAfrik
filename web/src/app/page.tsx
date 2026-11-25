import { ToneShell } from "@/components/ToneShell";
import { Footer } from "@/components/Footer";

export default function Home() {
  return (
    <ToneShell tone="joyful">
      <main className="plain">
        <div className="wrap">
          <h1 className="plain-title">eventAfrik</h1>
          <p className="lead">Vous avez reçu une invitation ? Ouvrez le lien que l&apos;on vous a envoyé sur WhatsApp : il vous mène directement à votre page.</p>
          <p className="muted">Vous organisez un mariage, un baptême, un hommage ou un événement d&apos;entreprise ?</p>
          <p className="hero-actions">
            <a className="btn" href="/connexion">Espace organisateur</a>
            <a className="btn btn-quiet" href="/inscription">Créer un compte</a>
          </p>
        </div>
      </main>
      <Footer />
    </ToneShell>
  );
}
