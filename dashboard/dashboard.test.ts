namespace $.$$ {

	$mol_test({

		'articles filter resets page and narrows list'( $ ) {
			const page = $bog_agentalfa_dashboard_articles.make({ $ })
			$mol_assert_equal( page.items().length, 50 )
			page.page( 3 )
			$mol_assert_equal( page.page(), 3 )

			page.type( 'alfa_analytics' )
			$mol_assert_equal( page.page(), 1 )
			$mol_assert_ok( page.items().length > 0 )
			$mol_assert_ok( page.result().items.every( item => item.source_type === 'alfa_analytics' ) )

			page.type( '' )
			$mol_assert_equal( page.page(), 3 )
		},

		'opening article adds its page'( $ ) {
			const page = $bog_agentalfa_dashboard_articles.make({ $ })
			$mol_assert_equal( page.pages().length, 1 )
			$.$mol_state_arg.value( 'article', '1' )
			$mol_assert_like( page.pages(), [ page.List(), page.Article() ] )
			$mol_assert_equal( page.Article().id(), 1 )
			$.$mol_state_arg.value( 'article', null )
		},

		'article text is split into highlighted segments'( $ ) {
			const api = $bog_agentalfa_dashboard_api.make({ $ })
			const id = api.mock_db().articles.find( a => a.status === 'body_done' )!.id
			const article = $bog_agentalfa_dashboard_article.make({ $, api: ()=> api, id: ()=> id })
			const text = api.article( id ).text!
			const joined = article.segments().map( ( _, index )=> article.segment_text( index ) ).join( '' )
			$mol_assert_equal( joined, text )
			$mol_assert_ok( article.segments().some( ( _, index )=> article.segment_kind( index ) !== '' ) )
			$mol_assert_ok( article.segments().some( ( _, index )=> article.segment_overlap( index ) ) )
		},

		'sources mark stale rows'( $ ) {
			const page = $bog_agentalfa_dashboard_sources.make({ $ })
			const stale = page.list().filter( source => source.stale ).map( source => source.id )
			$mol_assert_ok( stale.length > 0 )
			$mol_assert_ok( page.row_stale( stale[ 0 ] ) )
			$mol_assert_equal( page.rows().length, page.list().length + 1 )
		},

		'every page renders on mock data without errors'( $ ) {
			const win = $.$mol_dom_context as unknown as Record< string, unknown >
			const global = globalThis as unknown as Record< string, unknown >
			global.ShadowRoot ??= win.ShadowRoot
			global.PointerEvent ??= win.MouseEvent
			$.$mol_link = class extends $.$mol_link {
				override uri_native() {
					return new URL( this.uri(), 'http://localhost/' )
				}
			}
			for( const spread of [ 'overview', 'sources', 'articles', 'llm' ] ) {
				$.$mol_state_arg.dict( spread === 'articles' ? { page: spread, article: '1' } : { page: spread } )
				const app = $bog_agentalfa_dashboard.make({ $ })
				$.$mol_dom_context.document.body.appendChild( app.dom_node() )
				app.dom_tree()
				const errors = [ ... app.dom_node().querySelectorAll( '[mol_view_error]' ) ]
					.map( node => `${ node.id }: ${ node.getAttribute( 'mol_view_error' ) }` )
				$mol_assert_like( [ spread, errors ], [ spread, [] ] )
				app.dom_node().remove()
				app.destructor()
			}
			$.$mol_state_arg.dict( {} )
		},

		'mode switch toggles live api'( $ ) {
			const app = $bog_agentalfa_dashboard.make({ $ })
			$mol_assert_equal( app.mode(), 'mock' )
			app.mode( 'live' )
			$mol_assert_ok( app.live() )
			$mol_assert_equal( app.Api().base(), 'http://localhost:8000' )
			app.base( 'http://api.local:9000/' )
			$mol_assert_equal( app.Api().base(), 'http://api.local:9000' )
			app.mode( 'mock' )
			app.base( '' )
			$.$mol_state_arg.dict( {} )
		},

	})

}
