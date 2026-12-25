import { Page } from '../../parts'
import './style.css'

export function Encounter({ id }: { id?: string }) {
  return <Page title="The Encounter" lead={'Nithya meets one famous guest every Sunday.'}><p className="muted">{id ?? ''}</p></Page>
}

export function Permission({ id }: { id?: string }) {
  return <Page title="Guest permission" lead={'A living guest needs a clear yes before we make a face or a voice.'}><p className="muted">{id ?? ''}</p></Page>
}
