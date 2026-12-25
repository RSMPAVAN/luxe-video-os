import { Page } from '../../parts'
import './style.css'

export function Approvals({ id }: { id?: string }) {
  return <Page title="Approvals" lead={'Scripts and videos that wait for your yes.'}><p className="muted">{id ?? ''}</p></Page>
}
