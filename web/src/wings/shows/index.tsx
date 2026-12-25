import { Page } from '../../parts'
import './style.css'

export function ShowsRoom({ id }: { id?: string }) {
  return <Page title="Shows" lead={'Animal stories, Potta Man and explainers, with every used story.'}><p className="muted">{id ?? ''}</p></Page>
}
