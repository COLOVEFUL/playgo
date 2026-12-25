// 自动生成。请运行 npm run contracts，勿手改。
export interface paths {
    "/api/app/exit": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Exit App
         * @description 只有本机同源页面可以请求停止拥有当前应用的服务。
         */
        post: operations["exit_app_api_app_exit_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/build": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Build Identity */
        get: operations["build_identity_api_build_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/engines/download": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Engine Download */
        post: operations["engine_download_api_engines_download_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/engines/select": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Engine Select */
        post: operations["engine_select_api_engines_select_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/engines/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Engine Status */
        get: operations["engine_status_api_engines_status_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/game/confirm-score": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Confirm Score */
        post: operations["confirm_score_api_game_confirm_score_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/game/dead-stones": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Set Dead Stones */
        post: operations["set_dead_stones_api_game_dead_stones_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/game/hint": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Hint */
        get: operations["hint_api_game_hint_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/game/hint/stream": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Hint Stream */
        get: operations["hint_stream_api_game_hint_stream_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/game/move": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Play Move */
        post: operations["play_move_api_game_move_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/game/new": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** New Game */
        post: operations["new_game_api_game_new_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/game/pass": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Pass Move */
        post: operations["pass_move_api_game_pass_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/game/resign": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Resign */
        post: operations["resign_api_game_resign_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/game/restore": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Restore Game */
        post: operations["restore_game_api_game_restore_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/game/resume": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Resume Game
         * @description 拒绝点目结果，返回对弈（手数不动；若轮到 AI 则重新驱动行棋）。
         */
        post: operations["resume_game_api_game_resume_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/game/retry-save": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Retry Save */
        post: operations["retry_save_api_game_retry_save_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/game/score": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Request Score
         * @description 对弈中主动点目：引擎判定死活并给出预览（已在点目则幂等返回）。
         */
        post: operations["request_score_api_game_score_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/game/suspend": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Suspend Game */
        post: operations["suspend_game_api_game_suspend_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/game/territory": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Territory */
        get: operations["territory_api_game_territory_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/game/undo": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Undo */
        post: operations["undo_api_game_undo_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/hint/variation": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Hint Variation
         * @description 只读推演，复盘和对局都从点击时的局面和候选主线出发。
         */
        post: operations["hint_variation_api_hint_variation_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/records": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Records */
        get: operations["records_api_records_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/records/{file_path}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Record Detail */
        get: operations["record_detail_api_records__file_path__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/records/cursor": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Remember Cursor */
        post: operations["remember_cursor_api_records_cursor_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/records/import": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Import Record
         * @description 接收原始文件，不依赖 multipart；校验成功才以 SGF 写入独立棋谱库路径。
         */
        post: operations["import_record_api_records_import_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/review/analyze": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Review Analyze */
        post: operations["review_analyze_api_review_analyze_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/review/hint": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Review Hint
         * @description 原谱前缀的单次补算。文件版本取自打开详情时读取的原始字节。
         */
        get: operations["review_hint_api_review_hint_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/review/hint/stream": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Review Hint Stream */
        get: operations["review_hint_stream_api_review_hint_stream_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/review/practice": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Practice */
        post: operations["practice_api_review_practice_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/review/snapshot": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Review Snapshot */
        get: operations["review_snapshot_api_review_snapshot_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/review/takeover": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Review Takeover
         * @description 复盘接管：从棋谱第 moves 手的局面起，开一盘黑白皆由玩家执的试下对局。
         *
         *     不限时、沿用棋谱贴目/棋盘尺寸/对局者名，终局不保存棋谱（cfg.takeover）。
         */
        post: operations["review_takeover_api_review_takeover_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/session/new": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Guarded New Game
         * @description 专用入口避免在确认期间服务退回旧协议时无条件创建新局。
         */
        post: operations["guarded_new_game_api_session_new_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/session/takeover": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Guarded Takeover */
        post: operations["guarded_takeover_api_session_takeover_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/session/trial": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Restore Trial
         * @description 按稳定 ID 恢复，不能让另一页刷新后的第 2 个位置代替原来选中的棋局。
         */
        post: operations["restore_trial_api_session_trial_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/state": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get State */
        get: operations["get_state_api_state_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /** Captures */
        Captures: {
            /** Black */
            black: number;
            /** White */
            white: number;
        };
        /** ClocksEvent */
        ClocksEvent: {
            /** Clocks */
            clocks: {
                [key: string]: components["schemas"]["ClockView"];
            };
            /** Instance Id */
            instance_id: string;
            /** Revision */
            revision: string;
            /** State Seq */
            state_seq: number;
            /**
             * Status
             * @enum {string}
             */
            status: "playing" | "scoring" | "ended";
            /**
             * To Play
             * @enum {integer}
             */
            to_play: 1 | 2;
            /**
             * Type
             * @constant
             */
            type: "clocks";
        };
        /** ClockView */
        ClockView: {
            /** Byo Left */
            byo_left: number;
            /** Byo Periods */
            byo_periods: number;
            /** Display */
            display: number;
            /** In Byo */
            in_byo: boolean;
            /** Main */
            main: number;
            /** Unlimited */
            unlimited: boolean;
        };
        /** CursorReq */
        CursorReq: {
            /** File */
            file: string;
            /** Moves */
            moves: number;
            /** Record Version */
            record_version: string;
        };
        /** DeadStonesReq */
        DeadStonesReq: {
            /** Points */
            points: number[];
            /** Revision */
            revision?: string | null;
        };
        /** DoneEvent */
        DoneEvent: {
            job: components["schemas"]["ReviewSnapshot"];
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "review_done";
        };
        /** DownloadReq */
        DownloadReq: {
            /** Ids */
            ids: string[];
        };
        /** ErrorEvent */
        ErrorEvent: {
            error: components["schemas"]["ErrPayload"];
            job: components["schemas"]["ReviewSnapshot"];
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "review_error";
        };
        /** ErrPayload */
        ErrPayload: {
            /** Args */
            args: {
                [key: string]: unknown;
            };
            /** Code */
            code: string;
        };
        /** Estimate */
        Estimate: {
            /** Score Lead Black */
            score_lead_black: number;
            /** Winrate Black */
            winrate_black: number;
        };
        /** Failure */
        Failure: {
            error: components["schemas"]["ErrPayload"];
        };
        /** GameAction */
        GameAction: {
            /** Revision */
            revision?: string | null;
        };
        /** GameState */
        GameState: {
            /** Ai Color */
            ai_color: (1 | 2) | null;
            /**
             * Ai Style
             * @enum {string}
             */
            ai_style: "rank" | "human";
            /** Ai Thinking */
            ai_thinking: boolean;
            /** Board */
            board: number[];
            captures: components["schemas"]["Captures"];
            /** Clocks */
            clocks: {
                [key: string]: components["schemas"]["ClockView"];
            };
            /** Dead Stones */
            dead_stones: number[];
            /** Difficulty */
            difficulty: string;
            /** Human Color */
            human_color: number;
            /** Id */
            id: string;
            /** Komi */
            komi: number;
            /** Last Move */
            last_move: number | null;
            /**
             * Mode
             * @enum {string}
             */
            mode: "pvp" | "ai";
            /** Moves */
            moves: components["schemas"]["MoveInfo"][];
            names: components["schemas"]["Names"];
            /** Position Id */
            position_id: string;
            result: components["schemas"]["Result"] | null;
            review_source: components["schemas"]["Source"] | null;
            /** Saved File */
            saved_file: string | null;
            score_preview: components["schemas"]["ScorePreview"] | null;
            /** Size */
            size: number;
            /**
             * Status
             * @enum {string}
             */
            status: "playing" | "scoring" | "ended";
            /** Takeover */
            takeover: boolean;
            time: components["schemas"]["Timing"];
            /**
             * To Play
             * @enum {integer}
             */
            to_play: 1 | 2;
        };
        /** HintFrame */
        HintFrame: {
            /** Ai Visits */
            ai_visits: number;
            /** Budget Visits */
            budget_visits: number;
            /** Engine Id */
            engine_id?: string | null;
            /** Move Count */
            move_count: number;
            /** Moves */
            moves: components["schemas"]["HintMove"][];
            /** Ownership */
            ownership: number[];
            /** Pass Score Lead Black */
            pass_score_lead_black: number | null;
            /** Pass Winrate Black */
            pass_winrate_black: number | null;
            /** Recommend Pass */
            recommend_pass: boolean;
            /** Record Version */
            record_version?: string | null;
            /**
             * Retained
             * @default false
             */
            retained?: boolean;
            /** Score Lead Black */
            score_lead_black: number;
            /** Stop Reason */
            stop_reason: ("visits" | "idle" | "error") | null;
            /** Thinking */
            thinking: boolean;
            /**
             * To Play
             * @enum {integer}
             */
            to_play: 1 | 2;
            /** Visits */
            visits: number;
            /** Winrate Black */
            winrate_black: number;
        };
        HintLine: components["schemas"]["HintFrame"] | components["schemas"]["Failure"];
        /** HintMove */
        HintMove: {
            /** Order */
            order: number;
            /** Point */
            point: number;
            /** Prior */
            prior?: number | null;
            /** Pv */
            pv?: (number | null)[];
            /** Score Lead Black */
            score_lead_black: number;
            /** Winrate Black */
            winrate_black: number;
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /** Idle */
        Idle: {
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            kind: "idle";
            /**
             * Status
             * @enum {string}
             */
            status: "paused" | "done";
        };
        /** JobReply */
        JobReply: {
            /**
             * Already Running
             * @default false
             */
            already_running?: boolean;
            job: components["schemas"]["ReviewSnapshot"];
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            kind: "job";
        };
        /** LineMove */
        LineMove: {
            /** Captured */
            captured: number[];
            /**
             * Color
             * @enum {integer}
             */
            color: 1 | 2;
            /** Point */
            point: number | null;
        };
        /** MoveInfo */
        MoveInfo: {
            /** Captured */
            captured: number[];
            /** Clock Left */
            clock_left: number;
            /**
             * Color
             * @enum {integer}
             */
            color: 1 | 2;
            /** N */
            n: number;
            /** Point */
            point: number | null;
        };
        /** MoveReq */
        MoveReq: {
            /** Point */
            point: number;
            /** Revision */
            revision?: string | null;
        };
        /** Names */
        Names: {
            /** Black */
            black: string;
            /** White */
            white: string;
        };
        /** NewGameReq */
        NewGameReq: {
            /**
             * Ai Style
             * @default auto
             */
            ai_style?: string;
            /**
             * Black Name
             * @default Black
             */
            black_name?: string;
            /** Decision */
            decision?: ("discard" | "suspend") | null;
            /**
             * Difficulty
             * @default 10k
             */
            difficulty?: string;
            /**
             * Human Color
             * @default 1
             * @enum {integer}
             */
            human_color?: 1 | 2;
            /**
             * Komi
             * @default 7.5
             */
            komi?: number;
            /**
             * Mode
             * @default pvp
             * @enum {string}
             */
            mode?: "pvp" | "ai";
            /** Revision */
            revision?: string | null;
            /**
             * Size
             * @default 19
             */
            size?: number;
            /**
             * Time Preset
             * @default standard
             */
            time_preset?: string;
            /**
             * White Name
             * @default White
             */
            white_name?: string;
        };
        /** PausedGame */
        PausedGame: {
            /** Id */
            id: string;
            /**
             * Mode
             * @enum {string}
             */
            mode: "pvp" | "ai";
            /** Move Count */
            move_count: number;
            names: components["schemas"]["Names"];
            /** Saved At */
            saved_at: string;
            /** Size */
            size: number;
            /**
             * Status
             * @enum {string}
             */
            status: "playing" | "scoring";
            /**
             * To Play
             * @enum {integer}
             */
            to_play: 1 | 2;
        };
        /** Pick */
        Pick: {
            /** Point */
            point: number | null;
            /** Score Lead Black */
            score_lead_black: number | null;
            /** Winrate Black */
            winrate_black: number | null;
        };
        /**
         * PracticeBasis
         * @description 题目打开时的黑方原始估值。相同模型和预算重算也可能改变答案。
         */
        PracticeBasis: {
            /** After */
            after: [
                number,
                number
            ];
            /** Before */
            before: [
                number,
                number
            ];
            /** Best */
            best: [
                number,
                number
            ];
            /** Point */
            point: number | null;
        };
        /** PracticeReply */
        PracticeReply: {
            estimate: components["schemas"]["Estimate"] | null;
            move: components["schemas"]["LineMove"];
        };
        /** PracticeReq */
        PracticeReq: {
            /** Backend */
            backend: string;
            basis?: components["schemas"]["PracticeBasis"] | null;
            /** File */
            file: string;
            /** Line */
            line?: ("played" | "top") | null;
            /** Model */
            model: string;
            /** N */
            n: number;
            /** Point */
            point: number | null;
            /** Record Version */
            record_version: string;
            /** Visits */
            visits: number;
        };
        /** Prefix */
        Prefix: {
            /** Backend */
            backend: string;
            /** File */
            file: string;
            /** Model */
            model: string;
            /**
             * Perspective
             * @constant
             */
            perspective: "black";
            /** Pick Version */
            pick_version: number;
            /** Positions */
            positions: components["schemas"]["ReviewPosition"][];
            /** Record Version */
            record_version: string;
            /** Visits */
            visits: number;
        } & {
            [key: string]: unknown;
        };
        /** ProgressEvent */
        ProgressEvent: {
            job: components["schemas"]["ReviewSnapshot"];
            position: components["schemas"]["ReviewPosition"];
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "review_progress";
        };
        /** ResignReq */
        ResignReq: {
            /** Color */
            color: number;
            /** Revision */
            revision?: string | null;
        };
        /** RestoreTrialReq */
        RestoreTrialReq: {
            /** Decision */
            decision?: ("discard" | "suspend") | null;
            /** Id */
            id: string;
            /** Revision */
            revision?: string | null;
        };
        /** Result */
        Result: {
            /** Margin */
            margin: number;
            /** Reason */
            reason: string;
            /** Sgf Result */
            sgf_result: string;
            /** Winner */
            winner: number | null;
        };
        ReviewControlReply: components["schemas"]["Idle"] | components["schemas"]["JobReply"];
        ReviewEvent: components["schemas"]["StatusEvent"] | components["schemas"]["ProgressEvent"] | components["schemas"]["DoneEvent"] | components["schemas"]["ErrorEvent"];
        /** ReviewPosition */
        ReviewPosition: {
            best: components["schemas"]["Pick"] | null;
            /** N */
            n: number;
            /** Ownership */
            ownership: number[];
            /** Score Lead Black */
            score_lead_black: number;
            /** Winrate Black */
            winrate_black: number;
        };
        /** ReviewQuickHint */
        ReviewQuickHint: {
            /** Move Count */
            move_count: number;
            /** Moves */
            moves: components["schemas"]["HintMove"][];
            /** Pass Score Lead Black */
            pass_score_lead_black: number | null;
            /** Pass Winrate Black */
            pass_winrate_black: number | null;
            /** Recommend Pass */
            recommend_pass: boolean;
            /** Record Version */
            record_version: string;
            /** Score Lead Black */
            score_lead_black: number;
            /**
             * To Play
             * @enum {integer}
             */
            to_play: 1 | 2;
            /** Winrate Black */
            winrate_black: number;
        };
        /** ReviewReq */
        ReviewReq: {
            /**
             * Action
             * @default auto
             * @enum {string}
             */
            action?: "auto" | "pause" | "resume" | "current";
            /** File */
            file: string;
            /**
             * Force
             * @default false
             */
            force?: boolean;
            /** Record Version */
            record_version?: string | null;
        };
        /** ReviewSnapshot */
        ReviewSnapshot: {
            analysis?: components["schemas"]["Prefix"] | null;
            /** Backend */
            backend?: string | null;
            error?: components["schemas"]["ErrPayload"] | null;
            /** Eta */
            eta?: number | null;
            /** File */
            file: string;
            /** Job Id */
            job_id: string;
            /** Model */
            model?: string | null;
            /** Progress */
            progress: number;
            /** Record Version */
            record_version: string;
            /** Seq */
            seq: number;
            /**
             * Status
             * @enum {string}
             */
            status: "queued" | "running" | "paused" | "done" | "error";
            /** Total */
            total: number;
            /** Visits */
            visits?: number | null;
        };
        /** ScorePreview */
        ScorePreview: {
            /** Black Area */
            black_area: number;
            /** Margin */
            margin: number;
            /** Ownership */
            ownership: number[];
            /** White Area */
            white_area: number;
            /** Winner */
            winner: number;
        };
        /** SelectReq */
        SelectReq: {
            /** Id */
            id: string;
        };
        /** SessionInfo */
        SessionInfo: {
            /** Error */
            error: string | null;
            /** Finishing */
            finishing: boolean;
            paused: components["schemas"]["PausedGame"] | null;
            /** Recovered */
            recovered: boolean;
            /** Revision */
            revision: string;
            /** Trial Error */
            trial_error: string | null;
            /** Trials */
            trials: components["schemas"]["TrialSummary"][];
        };
        /** SessionView */
        SessionView: {
            game: components["schemas"]["GameState"] | null;
            /** Instance Id */
            instance_id: string;
            session: components["schemas"]["SessionInfo"];
            /** State Seq */
            state_seq: number;
        };
        /** Source */
        Source: {
            /** File */
            file: string;
            /** Moves */
            moves: number;
            /** Version */
            version: string | null;
        };
        /** StateEvent */
        StateEvent: {
            game: components["schemas"]["GameState"] | null;
            /** Instance Id */
            instance_id: string;
            session: components["schemas"]["SessionInfo"];
            /** State Seq */
            state_seq: number;
            /**
             * Type
             * @constant
             */
            type: "state";
        };
        /** StateReply */
        StateReply: {
            /** Board Sizes */
            board_sizes: number[];
            /** Downloading */
            downloading: boolean;
            /** Engine */
            engine: {
                [key: string]: unknown;
            };
            game: components["schemas"]["GameState"] | null;
            /** Instance Id */
            instance_id: string;
            session: components["schemas"]["SessionInfo"];
            /** State Seq */
            state_seq: number;
        };
        /** StatusEvent */
        StatusEvent: {
            job: components["schemas"]["ReviewSnapshot"];
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "review_status";
        };
        /** SwitchReq */
        SwitchReq: {
            /** Decision */
            decision?: ("discard" | "suspend") | null;
            /** Revision */
            revision?: string | null;
        };
        /** TakeoverReq */
        TakeoverReq: {
            /** Decision */
            decision?: ("discard" | "suspend") | null;
            /** File */
            file: string;
            /** Moves */
            moves: number;
            /** Point */
            point?: number | null;
            /** Record Version */
            record_version?: string | null;
            /** Revision */
            revision?: string | null;
        };
        /** Timing */
        Timing: {
            /** Byo */
            byo: number;
            /** Main */
            main: number;
            /** Periods */
            periods: number;
        };
        /** TrialSummary */
        TrialSummary: {
            /** File */
            file: string;
            /** Id */
            id: string;
            /** Last Move */
            last_move: number | null;
            /** Move Count */
            move_count: number;
            names: components["schemas"]["Names"];
            /** Size */
            size: number;
            /** Source Move */
            source_move: number;
            /**
             * Status
             * @enum {string}
             */
            status: "playing" | "scoring" | "ended";
        };
        /** ValidationError */
        ValidationError: {
            /** Context */
            ctx?: Record<string, never>;
            /** Input */
            input?: unknown;
            /** Location */
            loc: (string | number)[];
            /** Message */
            msg: string;
            /** Error Type */
            type: string;
        };
        /** VariationFrame */
        VariationFrame: {
            /** Done */
            done: boolean;
            /** Move Count */
            move_count?: number | null;
            /** Moves */
            moves: components["schemas"]["LineMove"][];
            /** Record Version */
            record_version?: string | null;
        };
        VariationLine: components["schemas"]["VariationFrame"] | components["schemas"]["Failure"];
        /** VariationReq */
        VariationReq: {
            /** File */
            file?: string | null;
            /** Game Id */
            game_id?: string | null;
            /**
             * Limit
             * @default 10
             * @enum {integer}
             */
            limit?: 10 | 20;
            /** Moves */
            moves: number;
            /**
             * Played
             * @default false
             */
            played?: boolean;
            /** Position Id */
            position_id?: string | null;
            /** Pv */
            pv: (number | null)[];
            /** Record Version */
            record_version?: string | null;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    exit_app_api_app_exit_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["GameAction"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    build_identity_api_build_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    engine_download_api_engines_download_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DownloadReq"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    engine_select_api_engines_select_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SelectReq"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    engine_status_api_engines_status_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    confirm_score_api_game_confirm_score_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["GameAction"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_dead_stones_api_game_dead_stones_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DeadStonesReq"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    hint_api_game_hint_get: {
        parameters: {
            query?: {
                position_id?: string | null;
                previous?: boolean;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    } | null;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    hint_stream_api_game_hint_stream_get: {
        parameters: {
            query?: {
                position_id?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/x-ndjson": string;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    play_move_api_game_move_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MoveReq"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    new_game_api_game_new_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["NewGameReq"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    pass_move_api_game_pass_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["GameAction"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    resign_api_game_resign_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ResignReq"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    restore_game_api_game_restore_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SwitchReq"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    resume_game_api_game_resume_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["GameAction"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    retry_save_api_game_retry_save_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["GameAction"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    request_score_api_game_score_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["GameAction"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    suspend_game_api_game_suspend_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["GameAction"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    territory_api_game_territory_get: {
        parameters: {
            query?: {
                position_id?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    undo_api_game_undo_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["GameAction"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    hint_variation_api_hint_variation_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["VariationReq"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/x-ndjson": string;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    records_api_records_get: {
        parameters: {
            query?: {
                limit?: number;
                meta?: boolean;
                offset?: number;
                refresh?: boolean;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    } | {
                        [key: string]: unknown;
                    }[];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    record_detail_api_records__file_path__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                file_path: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    remember_cursor_api_records_cursor_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CursorReq"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    import_record_api_records_import_post: {
        parameters: {
            query: {
                filename: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    review_analyze_api_review_analyze_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReviewReq"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Idle"] | components["schemas"]["JobReply"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    review_hint_api_review_hint_get: {
        parameters: {
            query: {
                file: string;
                moves: number;
                record_version: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReviewQuickHint"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    review_hint_stream_api_review_hint_stream_get: {
        parameters: {
            query: {
                file: string;
                moves: number;
                record_version: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/x-ndjson": string;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    practice_api_review_practice_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PracticeReq"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PracticeReply"];
                    "application/x-ndjson": string;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    review_snapshot_api_review_snapshot_get: {
        parameters: {
            query: {
                file: string;
                record_version: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Idle"] | components["schemas"]["JobReply"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    review_takeover_api_review_takeover_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TakeoverReq"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    guarded_new_game_api_session_new_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["NewGameReq"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    guarded_takeover_api_session_takeover_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TakeoverReq"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    restore_trial_api_session_trial_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RestoreTrialReq"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_state_api_state_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StateReply"];
                };
            };
        };
    };
}
