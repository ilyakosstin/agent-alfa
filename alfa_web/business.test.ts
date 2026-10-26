namespace $.$$ {

	$mol_test( {

		'news entry points open the feed'( $ ) {
			const app = $bog_agentalfa_alfa_web_business.make( { $ } )
			;( app.Client() as any ).my_run = () => ( { state: 'none' } )              // без сети: у пользователя нет agent run
			$mol_assert_equal( app.Nav_agent().arg(), { client_news: 'feed', client_section: null, client_item: null, client_run: null, client_kbdoc: null } )
			$mol_assert_equal( app.Story_agent().arg(), { client_run: 'new', client_news: null, client_item: null, client_section: null } )
		},

		'only very important is labelled'() {
			$mol_assert_equal( $bog_agentalfa_alfa_web_business_level( 0.8 ), [ 'Очень важно', 'hi' ] )
			$mol_assert_equal( $bog_agentalfa_alfa_web_business_level( 0.55 ), [ '', 'mid' ] )
			$mol_assert_equal( $bog_agentalfa_alfa_web_business_level( 0.2 ), [ '', 'lo' ] )
		},

		'technical refs are hidden from text'() {
			$mol_assert_equal( $bog_agentalfa_alfa_web_business_clean( 'Ставка 14% (article:151#chunk:2), ключевая.' ), 'Ставка 14%, ключевая.' )
		},

		'chips: one per news and per bank document'() {
			const sources = [ { ref: 'article:1', url: 'https://x/1' }, { ref: 'article:2' } ]
			$mol_assert_equal( $bog_agentalfa_alfa_web_business_ref_keys( sources, [ 'article:1#chunk:0', 'article:1#chunk:3', 'article:2', 'alfa:d#p1', 'alfa:d#p2', 'company:U:f1' ] ), [ 'n:article:1', 'a:alfa:d#p1' ] )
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
