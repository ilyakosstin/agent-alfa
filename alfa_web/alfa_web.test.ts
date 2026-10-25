namespace $ {
	$mol_test({

		'client screen by default and console when section is set'( $ ) {
			const app = $bog_agentalfa_alfa_web.make({ $ })
			$.$mol_state_arg.dict({})
			$mol_assert_equal( app.screens()[ 0 ], app.Client_screen() )
			$.$mol_state_arg.value( 'section', 'kb' )
			$mol_assert_equal( app.screens()[ 0 ], app.Console_screen() )
			$.$mol_state_arg.dict({})
		},

		'both screens share one api'( $ ) {
			const app = $bog_agentalfa_alfa_web.make({ $ })
			$mol_assert_equal( app.Client_screen().api(), app.Api() )
			$mol_assert_equal( app.Console_screen().api(), app.Api() )
		},

		'console link returns to client screen'( $ ) {
			const app = $bog_agentalfa_alfa_web.make({ $ })
			$mol_assert_like( app.Console_screen().Client().arg(), { section: null } )
			$mol_assert_like( app.Client_screen().Nav_console().arg(), { section: 'pipeline' } )
		},

	})
}
