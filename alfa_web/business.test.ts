namespace $.$$ {

	$mol_test( {

		'menu sections open a stub and highlight the item'( $ ) {
			const app = $bog_agentalfa_alfa_web_business.make( { $ } )
			$mol_assert_equal( app.Nav_requests().arg(), { client_section: 'requests', client_news: null, client_item: null } )
			$mol_assert_equal( app.Nav_requests().current(), false )
			$.$mol_state_arg.value( 'client_section', 'requests' )
			$mol_assert_equal( app.Nav_requests().current(), true )
			$mol_assert_equal( app.Stub().title(), 'Заявки' )
		},

		'news entry points open the feed'( $ ) {
			const app = $bog_agentalfa_alfa_web_business.make( { $ } )
			$mol_assert_equal( app.Nav_agent().arg(), { client_news: 'feed', client_section: null } )
			$mol_assert_equal( app.Story_agent().arg(), { client_news: 'feed', client_section: null } )
		},

		'importance levels and bank offer'() {
			$mol_assert_equal( $bog_agentalfa_alfa_web_business_level( 0.8 ), [ 'Высокая важность', 'hi' ] )
			$mol_assert_equal( $bog_agentalfa_alfa_web_business_level( 0.55 ), [ 'Средняя важность', 'mid' ] )
			$mol_assert_equal( $bog_agentalfa_alfa_web_business_level( 0.2 ), [ 'Фон', 'lo' ] )
			const item = {
				title: 'ЦБ повысил ключевую ставку', importance: 0.8, actions: [], consequences: [],
				what_happened: [], why_it_matters: [], bank_view: [], no_bank_view: true, sources: [], basis: [],
			}
			$mol_assert_equal( $bog_agentalfa_alfa_web_business_offer( item ).title, 'Кредит с фиксированной ставкой' )
			$mol_assert_equal( $bog_agentalfa_alfa_web_business_offer( { ... item, title: 'Новые правила' } ).title, 'Персональный менеджер' )
		},

		'tasks in work with counters'( $ ) {
			const app = $bog_agentalfa_alfa_web_business.make( { $ } )
			$mol_assert_equal( app.tasks().length, $bog_agentalfa_alfa_web_business_tasks.length + 1 )
			$mol_assert_equal( app.task_title( 1 ), 'В работе у банка' )
			$mol_assert_equal( app.task_count( 1 ), 7 )
			$mol_assert_equal( app.task_tone( 5 ), 'off' )
		},

		'active requests show progress'( $ ) {
			const app = $bog_agentalfa_alfa_web_business.make( { $ } )
			$mol_assert_equal( app.requests().length, $bog_agentalfa_alfa_web_business_requests.length )
			$mol_assert_equal( app.request_info( 0 ), '09.04.2026 · ООО «Центрсвет Бутово»' )
			$mol_assert_equal( app.request_step( 0 ), '2 из 5' )
		},

		'only summary tab is current'( $ ) {
			const app = $bog_agentalfa_alfa_web_business.make( { $ } )
			$mol_assert_equal( app.tabs().map( ( _, index ) => app.tab_current( index ) ), [ true, false, false, false ] )
		},

	} )

}
