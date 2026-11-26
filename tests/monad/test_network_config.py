import pytest
from agentonomy_commerce.budget_network import NetworkConfig, RpcClient, verified_boundary

TOKEN = '0x' + '11' * 20
EXECUTOR = '0x' + '22' * 20
PAYEE = '0x' + '33' * 20

def config(**changes):
    return NetworkConfig(**dict(mode='local_anvil', chain_id=31337,
        rpc_urls=('http://127.0.0.1:8545', 'http://127.0.0.1:8546'),
        token=TOKEN, executor=EXECUTOR, payee=PAYEE, **changes))

def test_explicit_local_network_is_valid():
    assert config().network == 'eip155:31337'

@pytest.mark.parametrize('change', [
    {'mode': 'mainnet'}, {'chain_id': 137}, {'token': '0x' + '00'*20},
    {'rpc_urls': ('http://example.com', 'http://127.0.0.1:8545')},
    {'rpc_urls': ('http://user:pass@127.0.0.1:8545',)*2},
    {'token_decimals': 18}, {'gas_limit': True},
])
def test_invalid_network_fail_closed(change):
    values = dict(mode='local_anvil', chain_id=31337,
        rpc_urls=('http://127.0.0.1:8545','http://127.0.0.1:8546'),
        token=TOKEN, executor=EXECUTOR, payee=PAYEE)
    with pytest.raises(ValueError): NetworkConfig(**(values | change))

def test_public_mode_requires_two_distinct_https_endpoints_and_verified_delay():
    with pytest.raises(ValueError):
        NetworkConfig('monad_testnet', 10143, ('https://rpc.example',)*2, TOKEN, EXECUTOR, PAYEE)
    public = NetworkConfig('monad_testnet', 10143, ('https://rpc1.example','https://rpc2.example'), TOKEN, EXECUTOR, PAYEE)
    assert verified_boundary(public, 50) == 47
    assert verified_boundary(config(), 50) == 50
    with pytest.raises(ValueError): verified_boundary(public, 2)

def test_preflight_rpc_cannot_send_or_sign():
    rpc = RpcClient('http://127.0.0.1:8545', writable=False)
    for name in ['eth_sendRawTransaction','eth_sendTransaction','personal_sign','anvil_setBalance','evm_mine']:
        with pytest.raises(ValueError): rpc.call(name, [])


ME_EVM = 'http://118.175.0.249:8545'
ME_COMET = 'https://beta-hub-26657.explorer-testnet.me'


def me_config(**changes):
    return NetworkConfig(**(dict(mode='me_testnet', chain_id=400,
        rpc_urls=(ME_EVM, ME_COMET), token=TOKEN, executor=EXECUTOR, payee=PAYEE) | changes))


def test_me_testnet_pairs_one_evm_rpc_with_independent_https_cometbft():
    me = me_config()
    assert me.network == 'eip155:400'
    assert me.evm_rpc_url == ME_EVM
    assert me.cometbft_rpc_url == ME_COMET
    # CometBFT commits are final; there is no execution delay.
    assert verified_boundary(me, 50) == 50


@pytest.mark.parametrize('change', [
    {'chain_id': 10143},
    {'chain_id': 4000},
    # The independent CometBFT observation must be HTTPS.
    {'rpc_urls': (ME_EVM, 'http://beta-hub-26657.explorer-testnet.me')},
    # Both observations from one host are not independent.
    {'rpc_urls': ('http://118.175.0.249:8545', 'https://118.175.0.249:26657')},
    {'rpc_urls': ('http://user:pw@118.175.0.249:8545', ME_COMET)},
    {'rpc_urls': ('http://118.175.0.249:8545?x=1', ME_COMET)},
    {'rpc_urls': ('ftp://118.175.0.249:8545', ME_COMET)},
    {'rpc_urls': (ME_EVM,)},
])
def test_me_testnet_invalid_configuration_fails_closed(change):
    with pytest.raises(ValueError):
        me_config(**change)


def test_plain_http_stays_rejected_for_monad_public_rpc():
    with pytest.raises(ValueError):
        NetworkConfig('monad_testnet', 10143, ('http://rpc1.example', 'https://rpc2.example'),
            TOKEN, EXECUTOR, PAYEE)


def test_evm_and_cometbft_accessors_are_me_only():
    with pytest.raises(ValueError):
        config().cometbft_rpc_url


def test_two_evm_rpc_observation_path_refuses_me_testnet():
    from agentonomy_commerce.budget_observations import fetch_observations
    with pytest.raises(ValueError):
        fetch_observations(me_config(), '0x' + 'ab' * 32)
