namespace $.$$ {

	$mol_test( {

		'agent entry points open the agent panel'( $ ) {
			const app = $bog_agentalfa_business.make( { $ } )
			$mol_assert_equal( app.Nav_agent().uri(), app.agent_uri() )
			$mol_assert_equal( app.Story_agent().uri(), app.agent_uri() )
		},

		'tasks in work with counters'( $ ) {
			const app = $bog_agentalfa_business.make( { $ } )
			$mol_assert_equal( app.tasks().length, $bog_agentalfa_business_tasks.length + 1 )
			$mol_assert_equal( app.task_title( 1 ), 'В работе у банка' )
			$mol_assert_equal( app.task_count( 1 ), 7 )
			$mol_assert_equal( app.task_tone( 5 ), 'off' )
		},

		'active requests show progress'( $ ) {
			const app = $bog_agentalfa_business.make( { $ } )
			$mol_assert_equal( app.requests().length, $bog_agentalfa_business_requests.length )
			$mol_assert_equal( app.request_info( 0 ), '09.04.2026 · ООО «Центрсвет Бутово»' )
			$mol_assert_equal( app.request_step( 0 ), '2 из 5' )
		},

		'only summary tab is current'( $ ) {
			const app = $bog_agentalfa_business.make( { $ } )
			$mol_assert_equal( app.tabs().map( ( _, index ) => app.tab_current( index ) ), [ true, false, false, false ] )
		},

	} )

}
