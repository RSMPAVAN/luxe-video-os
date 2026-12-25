import { Page } from '../../parts'
import './style.css'

export function PostPack({ id }: { id?: string }) {
  return <Page title="Post pack" lead={'Everything needed to post one video.'}><p className="muted">{id ?? ''}</p></Page>
}
