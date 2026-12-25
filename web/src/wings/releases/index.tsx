import { Page } from '../../parts'
import './style.css'

export function Releases({ id }: { id?: string }) {
  return <Page title="Release calendar" lead={'First releases, and the same videos again every 10 days.'}><p className="muted">{id ?? ''}</p></Page>
}
