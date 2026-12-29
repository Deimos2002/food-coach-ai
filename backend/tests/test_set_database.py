import json

import httpx
import pytest

from scripts.set_database import direct_url, save_secrets, with_login

NEON = 'postgresql://owner:p%40ss@ep-a-b-1-pooler.eu-central-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require'


def test_neon_address_becomes_a_direct_driver_address():
    url = direct_url(f'  {NEON}\r\n')
    assert url.drivername == 'postgresql+psycopg'
    assert url.host == 'ep-a-b-1.eu-central-1.aws.neon.tech'
    assert (url.username, url.password, url.database) == ('owner', 'p@ss', 'neondb')
    assert dict(url.query) == {'sslmode': 'require', 'channel_binding': 'require'}


def test_copied_psql_command_is_accepted():
    assert direct_url(f"psql '{NEON}'").host == 'ep-a-b-1.eu-central-1.aws.neon.tech'


@pytest.mark.parametrize('text', [
    '', 'hello', 'https://owner:pw@host/db', 'postgresql://owner@host/db',
    'postgresql://owner:****************@host/db', 'postgresql://owner:pw@host',
    'postgresql://owner:pw@host/db?sslmode=disable', 'postgresql://owner:pw@host/db?sslmode=prefer',
])
def test_anything_else_is_refused_without_repeating_it(text):
    with pytest.raises(SystemExit) as stopped:
        direct_url(text)
    assert 'pw' not in str(stopped.value) and 'owner' not in str(stopped.value)


def test_encryption_is_added_when_the_address_does_not_mention_it():
    assert direct_url('postgresql://owner:pw@host/db').query['sslmode'] == 'require'


def test_app_address_keeps_everything_but_the_login():
    url = with_login(direct_url(NEON), 'foodcoach_app', 'x/y+z')
    assert (url.username, url.password) == ('foodcoach_app', 'x/y+z')
    assert url.host == 'ep-a-b-1.eu-central-1.aws.neon.tech' and url.query['sslmode'] == 'require'


def test_both_addresses_are_written_to_the_vault():
    seen = {}

    def handle(request):
        assert request.method == 'PUT' and request.headers['authorization'] == 'Bearer t'
        seen[request.url.path] = json.loads(request.content)['value']
        return httpx.Response(200, json={})

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        save_secrets(client, 'https://v.vault.azure.net/', 't', {'a': '1', 'b': '2'})
    assert seen == {'/secrets/a': '1', '/secrets/b': '2'}


def test_a_refused_write_stops_with_the_secret_name_only():
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(403)))
    with client, pytest.raises(SystemExit) as stopped:
        save_secrets(client, 'https://v.vault.azure.net', 't', {'a': 'hush'})
    assert 'a' in str(stopped.value) and '403' in str(stopped.value)
    assert 'hush' not in str(stopped.value)
