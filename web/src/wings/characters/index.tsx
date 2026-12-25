import { Page } from '../../parts'
import './style.css'

export function Characters({ id }: { id?: string }) {
  return <Page title="Character library" lead={'Every character sheet, ours and the brands\'.'}><p className="muted">{id ?? ''}</p></Page>
}
