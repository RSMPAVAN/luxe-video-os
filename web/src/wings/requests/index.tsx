import { Page } from '../../parts'
import './style.css'

export function RequestDetails({ id }: { id?: string }) {
  return <Page title="Request details" lead={'Change something, and the work starts again from the step it touches.'}><p className="muted">{id ?? ''}</p></Page>
}
