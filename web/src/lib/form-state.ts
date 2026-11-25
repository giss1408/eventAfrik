/** What a form action hands back to the form: an error to show, or a success (with an optional link to share). */
export interface FormState {
  ok?: boolean;
  error?: string;
  notice?: string;
  link?: string;
  fields?: Record<string, string>;
}
