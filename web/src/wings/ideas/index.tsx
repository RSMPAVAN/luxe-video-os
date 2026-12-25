import { Page } from '../../parts'
import './style.css'

export function Ideas({ id }: { id?: string }) {
  return <Page title="My ideas" lead="Give a topic and what you know. The crew makes the film."><p className="muted">{id ?? ''}</p></Page>
}
