vim.api.nvim_create_user_command("Viframe", function(opts)
  require("viframe").open(opts.args)
end, { nargs = "*" })
