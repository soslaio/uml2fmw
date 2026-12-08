import { Link } from 'react-router';
import { useAuth } from '../auth';
import { MODELS } from '../config';
import { APP_DESCRIPTION, APP_TITLE } from '../generated/models';

export default function HomePage() {
  const { can } = useAuth();
  const visible = MODELS.filter((model) => model.menu && can(model.key, 'view'));
  return (
    <>
      <h1>{APP_TITLE}</h1>
      {APP_DESCRIPTION && <p>{APP_DESCRIPTION}</p>}
      {visible.length === 0 && <p>Your roles don't give access to any page yet. Ask an administrator.</p>}
      <ul className="cards">
        {visible.map((model) => (
          <li key={model.key}>
            <Link to={`/${model.key}`}>{model.labelPlural}</Link>
            {model.description && <p>{model.description}</p>}
          </li>
        ))}
      </ul>
    </>
  );
}
