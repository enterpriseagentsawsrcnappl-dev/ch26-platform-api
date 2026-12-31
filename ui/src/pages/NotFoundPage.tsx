import { Link } from 'react-router-dom';
import { EmptyState } from '../components/ui';

export function NotFoundPage() {
  return (
    <>
      <EmptyState title="Page not found" text="This path is not in the left menu." icon="shield" />
      <p className="row" style={{ justifyContent: 'center' }}>
        <Link to="/">Back to the overview</Link>
      </p>
    </>
  );
}
