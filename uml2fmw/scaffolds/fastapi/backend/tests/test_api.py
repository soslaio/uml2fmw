"""The generated API: a create/read/update/list/delete round trip for every model (as an administrator)."""

import pytest

from .spec import MODELS, Factory, missing_pk


def test_health(client):
    assert client.get('/api/health').json() == {'status': 'ok'}


@pytest.mark.parametrize('endpoint', sorted(MODELS))
def test_empty_list(admin, endpoint):
    response = admin.get('/api/%s' % endpoint)
    assert response.status_code == 200
    assert response.json() == {'items': [], 'total': 0}


@pytest.mark.parametrize('endpoint', sorted(MODELS))
def test_crud_round_trip(admin, endpoint):
    factory = Factory(admin)
    created = factory.create(endpoint)
    pk = created[MODELS[endpoint]['pk']]
    url = '/api/%s/%s' % (endpoint, pk)

    assert admin.get(url).json() == created

    listed = admin.get('/api/%s' % endpoint, params={'limit': 1000}).json()
    assert listed['total'] >= 1
    assert created in listed['items']

    update = MODELS[endpoint]['update']
    if update is not None:
        name, kind, options = update
        value = factory.sample(kind, options)
        response = admin.patch(url, json={name: value})
        assert response.status_code == 200, response.text
        assert admin.get(url).json()[name] == response.json()[name]

    assert admin.delete(url).status_code == 204
    assert admin.get(url).status_code == 404


@pytest.mark.parametrize('endpoint', sorted(MODELS))
def test_missing_object(admin, endpoint):
    url = '/api/%s/%s' % (endpoint, missing_pk(endpoint))
    assert admin.get(url).status_code == 404
    assert admin.delete(url).status_code == 404


@pytest.mark.parametrize('endpoint', sorted(MODELS))
def test_invalid_data_is_rejected(admin, endpoint):
    required = [f for f in MODELS[endpoint]['fields'] if f[2]] + [r for r in MODELS[endpoint]['refs'] if r[2]]
    if not required:
        pytest.skip('%s has no required fields' % endpoint)
    assert admin.post('/api/%s' % endpoint, json={}).status_code == 422
