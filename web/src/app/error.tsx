"use client";

export default function ErrorPage({ reset }: { error: Error; reset: () => void }) {
  return (
    <main className="plain tone" data-tone="joyful">
      <div className="wrap">
        <h1 className="plain-title">Un problème est survenu</h1>
        <p className="lead">La page n&apos;a pas pu s&apos;afficher. Vérifiez votre connexion puis réessayez.</p>
        <button className="btn btn-primary" onClick={reset}>Réessayer</button>
      </div>
    </main>
  );
}
