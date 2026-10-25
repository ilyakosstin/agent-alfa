namespace $ {
	$mol_test({

		'refresh keeps the same object when the answer is unchanged'( $ ) {
			let calls = 0
			$.$mol_fetch = class extends $.$mol_fetch {
				static override json( input: RequestInfo ) {
					calls ++
					return { state: 'idle', n: 1 }
				}
			}
			const api = $bog_agentalfa_alfa_web_api.make({ $ })
			api.refresh( '/pipeline/status' )
			const first = api.live_data( '/pipeline/status' )
			api.refresh( '/pipeline/status' )
			$mol_assert_equal( calls, 2 )
			$mol_assert_equal( api.live_data( '/pipeline/status' ), first )
		},

		'refresh replaces the object when the answer changed'( $ ) {
			let n = 0
			$.$mol_fetch = class extends $.$mol_fetch {
				static override json( input: RequestInfo ) {
					return { n: ++ n }
				}
			}
			const api = $bog_agentalfa_alfa_web_api.make({ $ })
			api.refresh( '/x' )
			const first = api.live_data< { n: number } >( '/x' )
			api.refresh( '/x' )
			$mol_assert_equal( first!.n, 1 )
			$mol_assert_equal( api.live_data< { n: number } >( '/x' )!.n, 2 )
		},

	})
}
