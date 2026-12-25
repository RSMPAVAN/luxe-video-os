import { Page } from '../../parts'
import './style.css'

export function Movies({ id }: { id?: string }) {
  return <Page title="Movies" lead={'This week\'s movies, and whose opinion each video uses.'}><p className="muted">{id ?? ''}</p></Page>
}

export function AddReview({ id }: { id?: string }) {
  return <Page title="Add my review" lead={'Tell us what you felt. We write it in your words.'}><p className="muted">{id ?? ''}</p></Page>
}
