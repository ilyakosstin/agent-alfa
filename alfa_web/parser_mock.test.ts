namespace $ {

	const now = Date.parse( '2026-10-21T18:00:00Z' )
	const db = ()=> $bog_agentalfa_alfa_web_parser_mock_db( now )

	$mol_test({

		'mock list filters, sorts and paginates'() {
			const all = $bog_agentalfa_alfa_web_parser_mock_articles( db(), new URLSearchParams( 'page_size=10&page=2' ) )
			$mol_assert_equal( all.total, 320 )
			$mol_assert_equal( all.items.length, 10 )
			$mol_assert_equal( all.page, 2 )

			const body = $bog_agentalfa_alfa_web_parser_mock_articles( db(), new URLSearchParams( 'status=body_done&min_relevance=0.5&sort=relevance&page_size=200' ) )
			$mol_assert_ok( body.total > 0 )
			$mol_assert_ok( body.items.every( a => a.status === 'body_done' && a.business_relevance! >= 0.5 ) )
			for( let i = 1; i < body.items.length; ++i ) $mol_assert_ok( body.items[ i - 1 ].business_relevance! >= body.items[ i ].business_relevance! )

			const alfa = $bog_agentalfa_alfa_web_parser_mock_articles( db(), new URLSearchParams( 'type=alfa_analytics&page_size=200' ) )
			$mol_assert_ok( alfa.total > 0 )
			$mol_assert_ok( alfa.items.every( a => a.source_type === 'alfa_analytics' ) )
		},

		'mock article quotes point into text'() {
			const store = db()
			const id = store.articles.find( a => a.status === 'body_done' )!.id
			const article = $bog_agentalfa_alfa_web_parser_mock_article( store, id )!
			$mol_assert_ok( article.facts.length > 0 )
			for( const fact of article.facts ) {
				if( fact.start === null || fact.end === null ) continue
				$mol_assert_equal( article.text!.slice( fact.start, fact.end ), fact.quote )
			}
		},

		'mock stats are consistent with list'() {
			const stats = $bog_agentalfa_alfa_web_parser_mock_stats( db(), 14 )
			$mol_assert_equal( stats.by_day.length, 14 )
			$mol_assert_equal( stats.relevance_histogram.length, 10 )
			const by_day = stats.by_day.reduce( ( sum, day )=> sum + Object.values( day.by_status ).reduce( ( a, b )=> a + b, 0 ), 0 )
			$mol_assert_equal( by_day, stats.totals.articles )
		},

		'mock fetch routes like the api'() {
			const store = db()
			$mol_assert_like( $bog_agentalfa_alfa_web_parser_mock_fetch( store, '/api/health' ), { ok: true, db: true, version: 'mock' } )
			$mol_assert_equal( ( $bog_agentalfa_alfa_web_parser_mock_fetch( store, '/api/sources' ) as unknown[] ).length, store.sources.length )
			$mol_assert_fail( ()=> $bog_agentalfa_alfa_web_parser_mock_fetch( store, '/api/articles/999999' ), '404 Not Found: /api/articles/999999' )
		},

	})

}
