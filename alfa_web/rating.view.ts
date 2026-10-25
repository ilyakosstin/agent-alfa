namespace $.$$ {

	export class $bog_agentalfa_alfa_web_rating extends $.$bog_agentalfa_alfa_web_rating {

		override ds( next?: string ) {
			return this.Store().ds( next )
		}

		override datasets() {
			return Object.fromEntries( this.Store().datasets().datasets.map( ( d: any ) => [ d.id, d.title ] ) )
		}

		override tab( next?: string ) {
			return this.$.$mol_state_arg.value( 'rtab', next ) ?? 'overview'
		}

		override Current() {
			switch( this.tab() ) {
				case 'profiles': return this.Profiles()
				case 'stories': return this.Stories()
				case 'rank': return this.Rank()
				case 'quality': return this.Quality()
				case 'resources': return this.Resources()
				case 'llm': return this.Llm()
				case 'jobs': return this.Jobs()
				default: return this.Overview()
			}
		}

		detail() {
			const arg = this.$.$mol_state_arg
			if( arg.value( 'ronboard' ) ) return 'onboard'
			if( arg.value( 'rprofile' ) ) return 'profile'
			if( arg.value( 'rstory' ) ) return 'story'
			if( arg.value( 'rjob' ) ) return 'job'
			return ''
		}

		override pages() {
			return [ this.Main(), ... this.detail() ? [ this.Detail() ] : [] ]
		}

		override Detail_body() {
			switch( this.detail() ) {
				case 'onboard': return this.Onboard()
				case 'profile': return this.Profile()
				case 'story': return this.Story()
				default: return this.Job()
			}
		}

		override detail_title() {
			const arg = this.$.$mol_state_arg
			switch( this.detail() ) {
				case 'onboard': return 'Новая компания: анкета'
				case 'profile': return this.Store().companies().find( c => c.id === arg.value( 'rprofile' ) )?.name || arg.value( 'rprofile' )!
				case 'story': return this.Story_title()
				default: return `Задача ${ arg.value( 'rjob' ) }`
			}
		}

		Story_title() {
			const store = this.Store()
			return store.json< any >( `/rating/${ store.ds() }/stories/${ this.$.$mol_state_arg.value( 'rstory' ) }` ).title
		}

		override close_arg() {
			return { rprofile: null, rstory: null, rjob: null, ronboard: null }
		}

	}

}
