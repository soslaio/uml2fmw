import { Link } from 'react-router';

export default function NotAllowed() {
  return (
    <>
      <h1>Not allowed</h1>
      <p>You don't have permission to see this page. Ask an administrator if you need access.</p>
      <p>
        <Link to="/">Back to the home page</Link>
      </p>
    </>
  );
}
