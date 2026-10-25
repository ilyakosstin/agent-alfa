namespace $.$$ {

	export class $bog_agentalfa_alfa_web_pipeline extends $.$bog_agentalfa_alfa_web_pipeline {

		override tab( next?: string ) {
			return this.$.$mol_state_arg.value( 'ptab', next === 'feed' ? null : next ) || 'feed'
		}

		override tab_options() {
			const unread = this.api().pipeline_status().unread_notifications
			return {
				feed: 'Лента сюжетов',
				notes: unread ? `Уведомления (${ unread })` : 'Уведомления',
				progress: 'Ход обработки',
				cycles: 'Циклы',
				settings: 'Настройки',
			}
		}

		override content() {
			switch( this.tab() ) {
				case 'notes': return [ this.Notes() ]
				case 'progress': return [ this.Progress() ]
				case 'cycles': return [ this.Cycles() ]
				case 'settings': return [ this.Settings() ]
				default: return [ this.Feed() ]
			}
		}

		current_item() {
			return Number( this.$.$mol_state_arg.value( 'pitem' ) ?? 0 )
		}

		override item_id( id: number ) {
			return id
		}

		override pages() {
			const item = this.current_item()
			return [ this.Main(), ... item ? [ this.Item( item ) ] : [] ]
		}

	}

}
